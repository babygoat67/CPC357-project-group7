# Tun-Lin, Burkot and Kay (2000), Medical and Veterinary Entomology 14, 31-37
ZERO_C = 8.3
ADULT_DEGREE_DAYS = 181.2
MAX_C = 35.0
ASSUMED_C = 28.0


def growth_per_day(temp_c: float | None) -> float:
    temp = ASSUMED_C if temp_c is None else min(temp_c, MAX_C)
    return max(0.0, temp - ZERO_C) / ADULT_DEGREE_DAYS


def days_to_adults(growth: float, temp_c: float | None) -> float | None:
    speed = growth_per_day(temp_c)
    return max(0.0, 1 - growth) / speed if speed else None
