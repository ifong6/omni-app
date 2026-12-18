"""Convert a numeric amount to Chinese financial uppercase (大寫金額).

Best-effort — returns "" if the input can't be parsed or is out of range, so
the caller can leave the receipt's Chinese-amount field blank for manual entry.
"""

from decimal import Decimal, InvalidOperation

_DIGITS = "零壹貳參肆伍陸柒捌玖"
_UNITS = ["", "拾", "佰", "仟"]          # within a 4-digit group
_GROUPS = ["", "萬", "億", "兆"]         # 10^4, 10^8, 10^12


def _int_to_chinese(n: int) -> str:
    if n == 0:
        return _DIGITS[0]
    groups = []
    while n > 0:
        groups.append(n % 10000)
        n //= 10000

    parts = []
    for gi in range(len(groups) - 1, -1, -1):
        g = groups[gi]
        if g == 0:
            # collapse consecutive zeros; add a single 零 if there's more below
            if parts and not parts[-1].endswith(_DIGITS[0]) and gi > 0:
                parts.append(_DIGITS[0])
            continue
        seg = ""
        started = False
        for pos in range(3, -1, -1):
            digit = (g // (10 ** pos)) % 10
            if digit == 0:
                if started and (g % (10 ** pos)) != 0:
                    seg += _DIGITS[0]
            else:
                seg += _DIGITS[digit] + _UNITS[pos]
                started = True
        parts.append(seg + _GROUPS[gi])
    out = "".join(parts).strip(_DIGITS[0])
    return out or _DIGITS[0]


# How the currency is written before the amount in words (澳門幣伍仟參佰圓整).
CURRENCY_NAMES = {"MOP": "澳門幣", "HKD": "港幣", "CNY": "人民幣", "RMB": "人民幣", "USD": "美元"}


def amount_to_chinese(amount, currency: str | None = None) -> str:
    """大寫金額. With a currency it is named first and 圓 is the unit, as on a receipt:
    amount_to_chinese(5300, "MOP") -> "澳門幣伍仟參佰圓整"; without one, "伍仟參佰元整"."""
    words = _amount_words(amount, "圓" if currency else "元")
    if not words or not currency:
        return words
    return CURRENCY_NAMES.get(currency.upper(), currency.upper()) + words


def _amount_words(amount, unit: str) -> str:
    try:
        d = Decimal(str(amount)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError, TypeError):
        return ""
    if d < 0 or d >= Decimal("10000000000000"):  # keep within 兆 range
        return ""

    whole = int(d)
    cents = int((d - whole) * 100)
    jiao, fen = divmod(cents, 10)

    result = _int_to_chinese(whole) + unit
    if jiao == 0 and fen == 0:
        return result + "整"
    if jiao:
        result += _DIGITS[jiao] + "角"
    if fen:
        result += _DIGITS[fen] + "分"
    elif jiao:
        result += "整"
    return result
