"""Deskmate deterministic gate — standalone challenge implementation.

Run: python3 gate.py
No model, network, TMS calls, or third-party packages are used.

Scope and limitations:
* auto_create is permission to proceed, not a POST or equipment assignment.
* Five-digit US ZIPs and ISO dates are checked for format, not source accuracy.
* Weight evidence supports one explicit pound-denominated mention only.
* Loads auto-create when the weight matches and no handling conflict is found.
  Handling the keywords cannot see passes through; this is a knowingly accepted
  risk. Replay the labeled emails to measure its cost.
* Absent or null special_handling is allowed unless the email has a known keyword.
* Review capacity is first-come, first-served within each share: handling stops
  at 90, and weight stops at 30. Unused category slots are not borrowed.
  This initial allocation favors handling claims; validate it with real traffic.
* Weight mismatches at or above 40,000 lb and exact-45,000 lb loads get a human.
* Rejections require correction/clarification; they are not silently discarded.
* WeeklyReviewBudget is an in-memory stub, shared across calls for ONE week.
  Production needs atomic durable storage and explicit week rollover. Restarting
  this process or using separate instances cannot enforce a platform-wide cap.
* This gate provides no booking deduplication, confidence estimate, prompt
  isolation, or guarantee against misleading/quoted source content.
* Added end-to-end p95 latency and bucket proportions require measurement;
  neither the +400 ms target nor routing yield is established by smoke checks.
"""

from dataclasses import dataclass, field
from typing import Literal, NamedTuple
import math
import re
from datetime import date
from decimal import Decimal
from threading import Lock

# Supplied business threshold; exactly 45,000 is not above it.
EQUIPMENT_WEIGHT_THRESHOLD_LBS = 45_000

# Operational limits.
MAX_WEEKLY_REVIEWS = 120
MAX_WEEKLY_HANDLING_REVIEWS = 90
MAX_WEEKLY_WEIGHT_REVIEWS = 30  # Planning allocation, not calibrated probabilities.
WEIGHT_REVIEW_FLOOR_LBS = 40_000  # Mismatches at or above this get a human.
MAX_EMAIL_CHARS = 64_000  # Local processing bound; longer messages need clarification.

REQUIRED_FIELDS = (
    "origin_zip",
    "dest_zip",
    "pickup_date",
    "weight_lbs",
    "commodity",
)



@dataclass
class WeeklyReviewBudget:
    """In-memory capacity stub: reuse one instance for the whole week.

    Reservation is atomic within this instance. It is not persisted or shared
    across processes. A production caller must supply a durable equivalent.
    Slots count gate admissions, not successful TMS bookings.
    """

    limit: int = MAX_WEEKLY_REVIEWS
    used: int = 0
    handling_used: int = 0
    _lock: Lock = field(default_factory=Lock, init=False, repr=False)

    def __post_init__(self) -> None:
        if type(self.limit) is not int or not 0 <= self.limit <= MAX_WEEKLY_REVIEWS:
            raise ValueError(f"Review limit must be an integer from 0 to {MAX_WEEKLY_REVIEWS}.")
        if type(self.used) is not int or not 0 <= self.used <= self.limit:
            raise ValueError("Used reviews must be an integer within the limit.")

        if (
            type(self.handling_used) is not int
            or not 0 <= self.handling_used <= min(self.used, MAX_WEEKLY_HANDLING_REVIEWS)
        ):
            raise ValueError("Invalid handling review count.")
        if self.used - self.handling_used > MAX_WEEKLY_WEIGHT_REVIEWS:
            raise ValueError("Invalid weight review count.")

    def try_reserve(self, kind: str) -> bool:
        if kind not in {"handling", "weight"}:
            raise ValueError("Review kind must be handling or weight.")
        with self._lock:
            if self.used >= self.limit:
                return False
            if kind == "handling":
                if self.handling_used >= MAX_WEEKLY_HANDLING_REVIEWS:
                    return False
                self.handling_used += 1
            elif self.used - self.handling_used >= MAX_WEEKLY_WEIGHT_REVIEWS:
                return False
            self.used += 1
            return True


Decision = Literal["auto_create", "hold_for_review", "reject"]


@dataclass(frozen=True)
class GateResult:
    decision: Decision
    reasons: list[str]


class WeightEvidence(NamedTuple):
    status: str
    reason: str


WEIGHT_PATTERN = re.compile(
    r"(?<![\w.,+-])"
    r"(?P<number>[+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
    r"(?:\.[0-9]+)?)"
    r"\s*(?P<unit>lbs?|pounds?|kgs?|kilograms?|tons?|tonnes?)\b",
    re.IGNORECASE,
)


def check_source_weight(
    extracted_weight: int | float,
    email_body: str,
) -> WeightEvidence:
    matches = list(WEIGHT_PATTERN.finditer(email_body))

    if not matches:
        return WeightEvidence(
            "unverified",
            "No explicitly labeled weight found in the email.",
        )

    # Conservative: multiple mentions may describe different loads,
    # corrections, packaging, or quoted messages.
    if len(matches) != 1:
        return WeightEvidence(
            "ambiguous",
            "Multiple weight mentions require clarification.",
        )

    match = matches[0]
    unit = match.group("unit").lower()

    if unit not in {"lb", "lbs", "pound", "pounds"}:
        return WeightEvidence(
            "unsupported_unit",
            "Source weight is not in pounds; conversion is not supported.",
        )

    source_weight = Decimal(
        match.group("number").replace(",", "")
    )
    model_weight = Decimal(str(extracted_weight))

    if source_weight <= 0:
        return WeightEvidence(
            "invalid_source",
            "Source weight must be positive.",
        )

    if source_weight != model_weight:
        near_threshold = max(source_weight, model_weight) >= WEIGHT_REVIEW_FLOOR_LBS

        return WeightEvidence(
            "near_threshold_mismatch" if near_threshold else "mismatch",
            "Extracted weight disagrees with the source"
            + (
                " with at least one value at or above the review floor."
                if near_threshold
                else "."
            ),
        )

    if source_weight == EQUIPMENT_WEIGHT_THRESHOLD_LBS:
        return WeightEvidence(
            "at_threshold",
            "Weight is exactly at the equipment threshold; equipment needs a human.",
        )

    return WeightEvidence(
        "matched",
        "Extracted weight matches the explicit source weight.",
    )
    
HANDLING_PATTERNS = {
    "tarp": re.compile(r"\b(?:tarp|tarps|tarped|tarping)\b", re.I),
    "team_drivers": re.compile(r"\bteam[\s-]+drivers?\b", re.I),
    "hazmat": re.compile(
        r"\b(?:hazmat|hazardous[\s-]+materials?)\b", re.I
    ),
}

NO_HANDLING_PATTERN = re.compile(
    r"\bno special handling(?: is)? required\b",
    re.I,
)


class HandlingEvidence(NamedTuple):
    status: str
    reason: str


def handling_terms(text: str) -> set[str]:
    return {
        name
        for name, pattern in HANDLING_PATTERNS.items()
        if pattern.search(text)
    }


def check_special_handling(
    extracted_handling: str | None,
    email_body: str,
) -> HandlingEvidence:
    source_terms = handling_terms(email_body)
    extracted_terms = handling_terms(extracted_handling or "")
    explicit_none = bool(NO_HANDLING_PATTERN.search(email_body))

    if explicit_none and source_terms:
        return HandlingEvidence(
            "ambiguous",
            "Email contains both handling keywords and a no-handling statement.",
        )

    if explicit_none:
        value = (extracted_handling or "").strip().lower()

        if value in {"", "none", "no special handling required"}:
            return HandlingEvidence(
                "matched",
                "Email explicitly states no special handling is required.",
            )

        return HandlingEvidence(
            "mismatch",
            "Extraction conflicts with the email's no-handling statement.",
        )

    if source_terms or extracted_terms:
        missing = source_terms - extracted_terms
        extra = extracted_terms - source_terms

        if missing or extra:
            return HandlingEvidence(
                "mismatch",
                "Handling keywords disagree: "
                f"missing={sorted(missing)}, extra={sorted(extra)}.",
            )

        return HandlingEvidence(
            "matched_keywords",
            "Supported handling keywords agree; context is not verified.",
        )

    return HandlingEvidence(
        "unverified",
        "No explicit no-handling statement or supported handling keywords.",
    )    

def evaluate_load(
    load: dict,
    email_body: str,
    *,
    review_budget: WeeklyReviewBudget,
) -> GateResult:
    """
    Decide whether booking may proceed.

    The shared weekly budget admits at most MAX_WEEKLY_REVIEWS review candidates.
    Exhausted capacity never promotes a risky extraction to auto_create.
    """

    errors = validate_output(load)

    if errors:
        return GateResult(
            decision="reject",
            reasons=[
                "Invalid extraction; correction or re-extraction required.",
                *errors,
            ],
        )

    if not isinstance(email_body, str) or not email_body.strip():
        return GateResult(
            decision="reject",
            reasons=["Source email is unavailable; booking cannot be verified."],
        )

    if len(email_body) > MAX_EMAIL_CHARS:
        return GateResult(
            decision="reject",
            reasons=["Email exceeds the local processing limit; clarification required."],
        )

    weight = check_source_weight(load["weight_lbs"], email_body)
    handling = check_special_handling(
        load.get("special_handling"),
        email_body,
    )

    review_reasons = []
    weight_review = weight.status in {"near_threshold_mismatch", "at_threshold"}

    # Identify explicit, potentially expensive disagreements.
    if handling.status in {"mismatch", "ambiguous"}:
        review_reasons.append(handling.reason)

    if weight_review:
        review_reasons.append(weight.reason)

    if review_reasons:
        if review_budget.try_reserve("weight" if weight_review else "handling"):
            return GateResult(
                decision="hold_for_review",
                reasons=review_reasons,
            )

        return GateResult(
            decision="reject",
            reasons=[
                *review_reasons,
                "Review category or total capacity exhausted; return for broker clarification.",
            ],
        )

    # Other uncertainty also blocks booking, but does not automatically
    # consume the scarce internal review budget.
    clarification_reasons = []

    if weight.status != "matched":
        clarification_reasons.append(weight.reason)

    if clarification_reasons:
        return GateResult(
            decision="reject",
            reasons=[
                *clarification_reasons,
                "Broker clarification required before booking.",
            ],
        )

    return GateResult(
            decision="auto_create",
            reasons=[
                "Output contract passes.",
                weight.reason,
                handling.reason,
            ],
        )

def validate_output(load: dict) -> list[str]:
    errors = []

    if not isinstance(load, dict):
        return ["Extraction must be a JSON object."]

    missing = [field for field in REQUIRED_FIELDS if field not in load]
    if missing:
        errors.append(f"Missing fields: {', '.join(missing)}")

    for field in ("origin_zip", "dest_zip"):
        if field in load:
            value = load[field]
            if not isinstance(value, str) or not re.fullmatch(
                r"[0-9]{5}", value
            ):
                errors.append(f"{field} must be a five-digit ZIP string.")

    if "pickup_date" in load:
        value = load["pickup_date"]
        try:
            if not isinstance(value, str) or not re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
            ):
                raise ValueError
            date.fromisoformat(value)
        except ValueError:
            errors.append("pickup_date must be a valid YYYY-MM-DD date.")

    if "weight_lbs" in load:
        weight = load["weight_lbs"]

        if isinstance(weight, bool) or not isinstance(weight, (int, float)):
            errors.append("weight_lbs must be numeric, excluding booleans.")
        elif weight <= 0:
            errors.append("weight_lbs must be positive.")
        elif isinstance(weight, float) and not math.isfinite(weight):
            errors.append("weight_lbs must be finite.")

    if "commodity" in load:
        value = load["commodity"]
        if not isinstance(value, str) or not value.strip():
            errors.append("commodity must be a nonempty string.")

    if "special_handling" in load:
        value = load["special_handling"]
        if value is not None and not isinstance(value, str):
            errors.append("special_handling must be a string or null.")

    return errors

if __name__ == "__main__":
    base_load = {
        "origin_zip": "98101",
        "dest_zip": "97201",
        "pickup_date": "2026-11-02",
        "weight_lbs": 40_000,
        "commodity": "packaged goods",
        "special_handling": "none",
    }

    # 1. Clear evidence: auto-create.
    clear_email = (
        "Packaged goods, 40,000 lbs. "
        "No special handling required."
    )

    result = evaluate_load(base_load, clear_email, review_budget=WeeklyReviewBudget())
    assert result.decision == "auto_create", result
    print("PASS: clear evidence -> auto_create")

    # 2. Handling disagreement with reserved capacity: hold.
    handling_email = "Packaged goods, 40,000 lbs. Hazmat required."

    result = evaluate_load(
        base_load,
        handling_email,
        review_budget=WeeklyReviewBudget(),
    )
    assert result.decision == "hold_for_review", result
    print("PASS: handling disagreement + slot -> hold_for_review")

    # 3. Same disagreement without capacity: never auto-create.
    result = evaluate_load(
        base_load,
        handling_email,
        review_budget=WeeklyReviewBudget(used=MAX_WEEKLY_REVIEWS, handling_used=MAX_WEEKLY_HANDLING_REVIEWS),
    )
    assert result.decision == "reject", result
    print("PASS: handling disagreement without slot -> reject")

    # 4. Weight disagreement across the threshold: hold.
    heavy_email = (
        "Packaged goods, 46,000 lbs. "
        "No special handling required."
    )

    result = evaluate_load(
        base_load,
        heavy_email,
        review_budget=WeeklyReviewBudget(),
    )
    assert result.decision == "hold_for_review", result
    print("PASS: threshold disagreement + slot -> hold_for_review")

    # 5. Capacity is shared across distinct email-processing attempts.
    budget = WeeklyReviewBudget()
    results = [
        evaluate_load(base_load, handling_email, review_budget=budget)
        for _ in range(125)
    ]
    assert sum(r.decision == "hold_for_review" for r in results) == 90
    assert sum(r.decision == "reject" for r in results) == 35
    weight_result = evaluate_load(base_load, heavy_email, review_budget=budget)
    assert weight_result.decision == "hold_for_review", weight_result
    print("PASS: handling stops at 90 and weight still gets a slot")

    # 6. Exactly 45,000 needs a human equipment decision.
    boundary_load = {**base_load, "weight_lbs": 45_000}
    boundary_email = "45,000 lbs. No special handling required."
    result = evaluate_load(
        boundary_load, boundary_email, review_budget=WeeklyReviewBudget()
    )
    assert result.decision == "hold_for_review", result
    print("PASS: matching boundary weight -> hold_for_review")

    # 7. Regression: a dropped zero goes to review.
    misread_load = {**base_load, "weight_lbs": 4_500}
    budget = WeeklyReviewBudget()
    result = evaluate_load(misread_load, boundary_email, review_budget=budget)
    assert result.decision == "hold_for_review", result
    assert budget.used == 1
    print("PASS: 4,500 vs 45,000 -> hold_for_review")

    # 8. Invalid output cannot consume a review slot.
    for value in ("45000", None, True, -100, float("nan"), float("inf")):
        budget = WeeklyReviewBudget()
        result = evaluate_load(
            {**base_load, "weight_lbs": value},
            clear_email,
            review_budget=budget,
        )
        assert result.decision == "reject", result
        assert budget.used == 0
    print("PASS: invalid weight values -> reject without review admission")

    # 9. Verify the cap under concurrent gate calls in one process.
    from concurrent.futures import ThreadPoolExecutor

    budget = WeeklyReviewBudget()
    def review_candidate(_):
        return evaluate_load(base_load, handling_email, review_budget=budget)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(review_candidate, range(125)))
    assert sum(r.decision == "hold_for_review" for r in results) == 90
    assert sum(r.decision == "reject" for r in results) == 35
    assert budget.used == 90
    print("PASS: concurrent calls respect the shared in-process cap")

    # 10. Correct everyday loads auto-create.
    for load, email in (
        ({**base_load, "special_handling": None}, "Packaged goods, 40,000 lbs."),
        ({**base_load, "commodity": "steel", "special_handling": "tarped"}, "Steel, 40,000 lbs. Must be tarped."),
        ({**base_load, "commodity": "solvent", "special_handling": "hazmat"}, "Solvent, 40,000 lbs. Hazmat."),
    ):
        result = evaluate_load(load, email, review_budget=WeeklyReviewBudget())
        assert result.decision == "auto_create", result
    no_key = {k: v for k, v in base_load.items() if k != "special_handling"}
    result = evaluate_load(no_key, "Packaged goods, 40,000 lbs.", review_budget=WeeklyReviewBudget())
    assert result.decision == "auto_create", result
    print("PASS: correct everyday loads -> auto_create")


    # 11. A handling keyword only in the extraction is a disagreement too.
    result = evaluate_load(
        {**base_load, "special_handling": "hazmat"},
        "Packaged goods, 40,000 lbs.",
        review_budget=WeeklyReviewBudget(),
    )
    assert result.decision == "hold_for_review", result
    print("PASS: handling keyword only in extraction -> hold_for_review")

    # 12. Weight admissions cannot consume handling's reserved capacity.
    budget = WeeklyReviewBudget()
    assert sum(budget.try_reserve("weight") for _ in range(125)) == 30
    assert sum(budget.try_reserve("handling") for _ in range(125)) == 90
    assert budget.used == 120
    print("PASS: 30 weight + 90 handling slots protected")

    # 13. Reject malformed restored state and unknown review categories.
    for kwargs in (
        {"handling_used": -1},
        {"used": 0, "handling_used": 1},
        {"used": 31, "handling_used": 0},
        {"used": 91, "handling_used": 91},
    ):
        try:
            WeeklyReviewBudget(**kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid budget accepted: {kwargs}")
    try:
        WeeklyReviewBudget().try_reserve("unknown")
    except ValueError:
        pass
    else:
        raise AssertionError("Unknown review category accepted")
    print("PASS: invalid budget states and categories rejected")

    # 14. Mixed concurrent requests preserve both category caps.
    budget = WeeklyReviewBudget()
    kinds = ["weight", "handling"] * 150
    with ThreadPoolExecutor(max_workers=8) as pool:
        accepted = list(pool.map(budget.try_reserve, kinds))
    assert sum(accepted) == 120
    assert budget.handling_used == 90
    assert budget.used - budget.handling_used == 30
    print("PASS: concurrent mixed reviews respect 90/30 allocation")
