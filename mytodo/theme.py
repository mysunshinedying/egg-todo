"""테마색. 파스텔은 바탕에, 같은 계열의 진한 색은 아이콘에 쓴다."""
# 이름, 채움(accent), 연한 줄(soft), 선(line), 아이콘, 보관함 아이콘, 어두울 때 연한 줄
PRESETS = {
    "pink": ("분홍", "#FEB6C1", "#FFE4E1", "#FEC0CB", "#CF6E82", "#A84A5F", "#372B2F"),
    "blue": ("하늘", "#B6D8FD", "#E1EDFE", "#C0DAFD", "#5E8DC2", "#3F6C9F", "#292F39"),
    "lavender": ("라벤더", "#DCCAE7", "#F0E6F5", "#E6D7F0", "#9C7BB3", "#7A5992", "#302B35"),
    "mint": ("민트", "#B9E6D4", "#E1F5ED", "#C9EDDA", "#4C9C80", "#33775F", "#29332E"),
    "red": ("빨강", "#E98A8E", "#FBE3E4", "#F2B9BB", "#C4545A", "#9A3A40", "#3A2A2B"),
    "yellow": ("노랑", "#F5DA8C", "#FDF3D3", "#F7E3A9", "#AD862A", "#7E5F18", "#37322A"),
    "black": ("검정", "#8C8792", "#E9E7EB", "#D3D0D6", "#4A4650", "#4A4650", "#303034"),
    "beige": ("베이지", "#E2D3BE", "#F5EEE4", "#EADFCF", "#A5845C", "#7E6342", "#35302A"),
}
GRAY = ("일코", "#B9BDC4", "#EDEEF0", "#DADCE0", "#767B84", "#5C6169", "#2B2C30")
CUSTOM = (("icon", "아이콘·체크칸"), ("accent", "체크한 칸·선"), ("soft", "보관함 줄"), ("body", "바탕"), ("ink", "글자"))


def light(color):
    v = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def contrast(a, b):
    a, b = sorted((light(a), light(b)))
    return (b + 0.05) / (a + 0.05)


def ink_on(color, want="#35313A"):
    """바탕색 위에서 읽히는 글자색. 고른 색이 안 읽히면 검정이나 흰색으로 바꾼다."""
    if contrast(color, want) >= 3.5:
        return want
    return max(("#1E1A24", "#FBF9FD"), key=lambda c: contrast(color, c))


def mix(a, b, k):
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - k) + int(b[i:i + 2], 16) * k):02X}" for i in (1, 3, 5))


def make(key, dark=False, own=None, office=False):
    if key == "custom" and own and not office:
        body = own["body"]
        dark = light(body) < 0.18
        t = dict(own, line=own["accent"], box=own["icon"], ink=ink_on(body, own["ink"]))
        t["hover"] = mix(body, own["soft"], .75)
    else:
        if office and key == "custom" and own:
            dark = light(own["body"]) < 0.18
        _, accent, soft, line, icon, box, dim = GRAY if office else PRESETS.get(key, PRESETS["pink"])
        if dark:
            t = dict(accent=accent, soft=dim, line="#4A444E", icon=accent, box=accent, body="#232326", ink="#FBF9FD",
                     hover=mix("#232326", accent, .13))
        else:
            t = dict(accent=accent, soft=soft, line=line, icon=icon, box=box, body="#FFFFFF", ink="#35313A", hover=soft)
    red = "#FF9FA2" if light(t["body"]) < 0.3 else "#9E0000"
    t.update(dark=dark, red=red, on_accent=ink_on(t["accent"]), on_soft=ink_on(t["soft"], t["ink"]),
             on_hover=ink_on(t["hover"], t["ink"]), done=mix(t["ink"], t["body"], .32), border=mix(t["line"], t["ink"], .12))
    t["hover_red"] = red if contrast(red, t["hover"]) > 3 else t["on_hover"]
    return t


def start_custom(t):
    """커스텀을 처음 열면 지금 쓰는 테마의 색에서 시작한다."""
    return {k: t[k] for k, _ in CUSTOM}
