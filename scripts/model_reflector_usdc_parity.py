#!/usr/bin/env python3
"""Synthetic, offline model of Reflector node v0.14.0-rc9 exchange guard.

No network calls. Reproduces the integer arithmetic in:
  reflector-node/src/utils/price-utils.js:getVolumeWeightedPrice

Illustrates a conditional case where most traded volume is quoted in USDC
but its USD conversion route is missing, so those quotes are treated at par.
This is a scenario model, not a live-market measurement.
"""

from __future__ import annotations

from dataclasses import dataclass

SCALE = 1_000_000
GUARD_LIMIT = 15


@dataclass
class Provider:
    name: str
    quote_volume: int
    dollar_volume: int

    @property
    def price(self) -> int:
        if self.quote_volume == 0 or self.dollar_volume == 0:
            return 0
        return self.dollar_volume * SCALE // self.quote_volume


def median_int(values: list[int]) -> int:
    values = sorted(v for v in values if v > 0)
    n = len(values)
    if n == 0:
        return 0
    if n % 2:
        return values[n // 2]
    return (values[n // 2 - 1] + values[n // 2]) // 2


def calculate(depeg_pct: int) -> dict:
    # 78% of quote volume uses USDC at par; 22% has a valid USD conversion.
    # Eight providers share the first group, two providers share the second.
    par_volumes = [975] * 8  # total 7,800 / 10,000 = 78%
    converted_volumes = [1100] * 2  # total 2,200 / 10,000 = 22%

    par_price = SCALE
    converted_price = SCALE * (100 - depeg_pct) // 100

    providers = [
        Provider(f"par_{i+1}", qv, par_price * qv // SCALE)
        for i, qv in enumerate(par_volumes)
    ] + [
        Provider(f"converted_{i+1}", qv, converted_price * qv // SCALE)
        for i, qv in enumerate(converted_volumes)
    ]

    med = median_int([p.price for p in providers])
    outside = [
        abs(p.price - med) * 100 > med * GUARD_LIMIT
        for p in providers
    ]
    cannot_tell = all(outside)
    kept = [True] * len(providers) if cannot_tell else [
        not is_outside for is_outside in outside
    ]

    kept_dollars = sum(p.dollar_volume for p, keep in zip(providers, kept) if keep)
    kept_asset_volume = sum(p.quote_volume for p, keep in zip(providers, kept) if keep)
    output_price = kept_dollars * SCALE // kept_asset_volume if kept_asset_volume else 0
    true_price = converted_price
    overstatement_bps = (
        (output_price - true_price) * 10_000 // true_price
        if true_price else 0
    )

    return {
        "depeg_pct": depeg_pct,
        "median": med,
        "guard": "cannot_tell" if cannot_tell else (
            "left_out" if any(outside) else "kept_all"
        ),
        "retained": sum(kept),
        "output_price": output_price,
        "true_price": true_price,
        "overstatement_bps": overstatement_bps,
    }


def main() -> None:
    print("depeg_pct,guard,retained,output_price,true_price,overstatement_pct")
    for depeg in (1, 2, 5, 10, 15, 16, 20, 30, 50):
        row = calculate(depeg)
        over_pct = row["overstatement_bps"] / 100
        print(
            f'{row["depeg_pct"]},{row["guard"]},{row["retained"]},'
            f'{row["output_price"] / SCALE:.6f},{row["true_price"] / SCALE:.6f},'
            f'{over_pct:.2f}'
        )


if __name__ == "__main__":
    main()
