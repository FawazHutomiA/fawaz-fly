"""Tata letak kursi dan harga. Fungsi murni, tanpa database."""

BUSINESS_ROWS = range(1, 4)  # 2-2
ECONOMY_ROWS = range(4, 31)  # 3-3
EXIT_ROWS = (12, 13)
FRONT_ROWS = range(4, 9)
BUSINESS_MULTIPLIER = 2.5
EXIT_SURCHARGE = 100_000
FRONT_SURCHARGE = 50_000
CABINS = ("economy", "business")


def rows(cabin: str) -> range:
    return BUSINESS_ROWS if cabin == "business" else ECONOMY_ROWS


def blocks(cabin: str) -> tuple[str, str]:
    """Huruf kursi di kiri dan kanan lorong."""
    return ("AC", "DF") if cabin == "business" else ("ABC", "DEF")


def all_seats(cabin: str) -> list[str]:
    return [f"{r}{c}" for r in rows(cabin) for c in "".join(blocks(cabin))]


def seat_info(seat: str, base_fare: int) -> dict | None:
    """Keterangan satu kursi, atau None jika kursi tidak ada di pesawat."""
    seat = seat.strip().upper()
    number, letter = seat[:-1], seat[-1:]
    if not (number.isascii() and number.isdigit()) or number.startswith("0"):
        return None
    row = int(number)
    cabin = "business" if row in BUSINESS_ROWS else "economy"
    if row not in rows(cabin) or letter not in "".join(blocks(cabin)):
        return None
    left, right = blocks(cabin)
    if letter in "AF":
        position = "window"
    elif letter in (left[-1], right[0]):
        position = "aisle"
    else:
        position = "middle"
    price = base_fare
    if cabin == "business":
        price = int(base_fare * BUSINESS_MULTIPLIER)
    elif row in EXIT_ROWS:
        price += EXIT_SURCHARGE
    elif row in FRONT_ROWS:
        price += FRONT_SURCHARGE
    return {
        "seat": seat,
        "cabin": cabin,
        "position": position,
        "exit_row": row in EXIT_ROWS,
        "extra_legroom": cabin == "business" or row in EXIT_ROWS,
        "price": price,
    }


def recommend(
    taken: set[str],
    base_fare: int,
    count: int,
    cabin: str = "economy",
    preference: str = "any",
    limit: int = 3,
) -> list[dict]:
    """Saran kursi bersebelahan dalam satu baris, termurah dulu.

    Satu sisi lorong diutamakan. Jika tidak muat, kursi sebaris yang melewati lorong dipakai.
    Kursi pintu darurat tidak disarankan karena punya syarat khusus.
    """
    left, right = blocks(cabin)
    for groups, across_aisle in (((left, right), False), ((left + right,), True)):
        options = []
        for row in rows(cabin):
            if row in EXIT_ROWS:
                continue
            for letters in groups:
                for start in range(len(letters) - count + 1):
                    names = [f"{row}{c}" for c in letters[start : start + count]]
                    if taken.intersection(names):
                        continue
                    infos = [seat_info(n, base_fare) for n in names]
                    if preference != "any" and all(i["position"] != preference for i in infos):
                        continue
                    options.append(
                        {
                            "seats": names,
                            "total": sum(i["price"] for i in infos),
                            "across_aisle": across_aisle,
                        }
                    )
        if options:
            options.sort(key=lambda o: (o["total"], int(o["seats"][0][:-1])))
            return options[:limit]
    return []
