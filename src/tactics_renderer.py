"""
SoccerPai — İnsan Eli Değmiş Editoryal Spor Dergisi & 2D Taktik Tahtası Motoru

Tasarım sistemi (DESIGN.md — The Athletic x İsviçre Baskı Spor Editoryali):
- Sıfır AI klişesi: Glassmorphism yok, neon glow yok, yuvarlak pill rozet yok, emoji krom yok.
- Mat karbon (#0E1014) ve arşiv spor dergisi kağıdı (#F2EFE9) arasında ritmik geçiş.
- 3 katmanlı tipografi: DejaVu Serif (manşet) + DejaVu Sans Mono (veri/yıl/indeks) + DejaVu Sans (etiket).
- Keskin mimari kenarlar (0-4px), 1px hairline çizgiler, tek renk kulüp mürekkep şeridi ve ince film/kağıt dokusu.
"""

import html
import logging
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from src.football_fetcher import CLUB_THEMES

logger = logging.getLogger(__name__)


def _esc(val: Any) -> str:
    return html.escape(str(val or "").strip())


def _editorial_css(primary: str, secondary: str, light_paper: bool = False) -> str:
    if light_paper:
        bg = "#F2EFE9"
        surface = "#E7E2D8"
        ink = "#111318"
        muted = "#595E69"
        hairline = "#C7C0B2"
        accent_text = primary if primary not in ("#111317", "#0A1F44") else "#B91C1C"
    else:
        bg = "#0E1014"
        surface = "#15181F"
        ink = "#F4F1EA"
        muted = "#8E95A4"
        hairline = "#282D38"
        accent_text = secondary

    return f"""
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      width: 1080px; height: 1920px; overflow: hidden;
      background: {bg};
      color: {ink};
      font-family: 'DejaVu Sans', sans-serif;
      position: relative;
    }}
    .grain {{
      position: absolute; inset: 0; pointer-events: none; opacity: 0.045;
      background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
    }}
    .stage {{
      position: absolute;
      top: 315px; bottom: 455px; left: 72px; right: 72px;
      display: flex; flex-direction: column; justify-content: center;
    }}
    .kicker-row {{
      display: flex; justify-content: space-between; align-items: center;
      border-top: 2px solid {ink};
      border-bottom: 1px solid {hairline};
      padding: 16px 0;
      margin-bottom: 38px;
      font-family: 'DejaVu Sans Mono', monospace;
      font-size: 22px; font-weight: 700; letter-spacing: 3px;
      text-transform: uppercase;
      color: {muted};
    }}
    .kicker-accent {{ color: {accent_text}; }}
    .serif-display {{
      font-family: 'DejaVu Serif', Georgia, serif;
      font-weight: 900; letter-spacing: -1.5px; line-height: 1.06;
      color: {ink};
    }}
    .mono {{
      font-family: 'DejaVu Sans Mono', monospace;
      letter-spacing: 2px; text-transform: uppercase;
    }}
    .rule {{ height: 1px; background: {hairline}; width: 100%; }}
    .accent-bar {{ width: 96px; height: 7px; background: {accent_text}; margin: 28px 0; }}
    .plate {{
      background: {surface};
      border: 1px solid {hairline};
      border-left: 7px solid {accent_text};
      padding: 40px 38px;
    }}
    """


def _render_hero_stat(data: dict, primary: str, secondary: str, club_name: str, idx: int) -> str:
    metric = _esc(data.get("metric") or "SON DAKİKA")
    label = _esc(data.get("label") or club_name)
    sub = _esc(data.get("sub") or "SÜPER LİG DOSYASI")
    return f"""
    <div class="stage">
      <div class="kicker-row">
        <span class="kicker-accent">{_esc(club_name)}</span>
        <span>SOCCERPAI // 0{idx + 1}</span>
      </div>
      <div class="mono" style="font-size:24px; color:#8E95A4; margin-bottom:18px;">{sub}</div>
      <div class="serif-display" style="font-size:132px; color:{secondary}; margin-bottom:24px;">{metric}</div>
      <div class="accent-bar"></div>
      <div class="serif-display" style="font-size:56px; line-height:1.18;">{label}</div>
    </div>
    """


def _render_pitch_lineup(data: dict, primary: str, secondary: str, club_name: str, idx: int) -> str:
    formation = _esc(data.get("formation") or "4-2-3-1")
    if isinstance(data.get("def"), list) and data.get("gk"):
        players = (
            [str(data.get("gk") or "KALECİ")]
            + [str(x) for x in (data.get("def") or [])[:4]]
            + [str(x) for x in (data.get("mid") or [])[:2]]
            + [str(x) for x in (data.get("att_mid") or [])[:3]]
            + [str(data.get("st") or "FORVET")]
        )
    else:
        players = data.get("players") or []
    if not isinstance(players, list) or len(players) < 6:
        players = ["KALECİ", "SAĞ BEK", "STOPER", "STOPER", "SOL BEK", "ÖN LİBERO", "MERKEZ", "SAĞ KANAT", "10 NUMARA", "SOL KANAT", "FORVET"]
    players = [str(p)[:13].upper() for p in players[:11]]
    while len(players) < 11:
        players.append(f"OYUNCU {len(players)+1}")

    coords = [
        (50, 88),
        (82, 71), (61, 74), (39, 74), (18, 71),
        (37, 54), (63, 54),
        (80, 35), (50, 36), (20, 35),
        (50, 16),
    ]
    nodes_html = ""
    for i, ((x, y), name) in enumerate(zip(coords, players), start=1):
        nodes_html += f"""
        <div style="position:absolute; left:{x}%; top:{y}%; transform:translate(-50%,-50%); text-align:center; width:168px;">
          <div style="width:48px; height:48px; margin:0 auto 6px; border-radius:50%;
            background:{primary}; border:2px solid #F4F1EA;
            display:flex; align-items:center; justify-content:center;
            font-family:'DejaVu Sans Mono',monospace; font-weight:800; font-size:20px; color:#F4F1EA;">{i}</div>
          <div style="background:#0E1014; border-bottom:3px solid {secondary};
            padding:5px 8px; font-family:'DejaVu Sans Mono',monospace; font-size:18px; font-weight:700;
            color:#F4F1EA; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{_esc(name)}</div>
        </div>
        """

    return f"""
    <div class="stage">
      <div class="kicker-row">
        <span class="kicker-accent">TAKTİK TAHTASI · {formation}</span>
        <span>{_esc(club_name)} // 0{idx + 1}</span>
      </div>
      <div style="position:relative; width:100%; height:900px; overflow:hidden;
        border:2px solid #F4F1EA;
        background: repeating-linear-gradient(180deg, #163E2A 0px, #163E2A 90px, #1B4A32 90px, #1B4A32 180px);">
        <div style="position:absolute; top:50%; left:0; right:0; height:2px; background:rgba(244,241,234,0.55);"></div>
        <div style="position:absolute; top:50%; left:50%; width:180px; height:180px; transform:translate(-50%,-50%); border:2px solid rgba(244,241,234,0.55); border-radius:50%;"></div>
        <div style="position:absolute; top:0; left:24%; right:24%; height:130px; border:2px solid rgba(244,241,234,0.55); border-top:none;"></div>
        <div style="position:absolute; bottom:0; left:24%; right:24%; height:130px; border:2px solid rgba(244,241,234,0.55); border-bottom:none;"></div>
        {nodes_html}
      </div>
    </div>
    """


def _render_stat_bars(data: dict, primary: str, secondary: str, club_name: str, idx: int, light_paper: bool) -> str:
    title = _esc(data.get("title") or "PERFORMANS VERİLERİ")
    rows = data.get("items") or []
    if not isinstance(rows, list) or not rows:
        rows = [
            {"label": "Veri 1", "value": "-", "pct": 50},
            {"label": "Veri 2", "value": "-", "pct": 50},
            {"label": "Veri 3", "value": "-", "pct": 50},
        ]
    bar_bg = "#D6CFC2" if light_paper else "#222630"
    bar_fill = primary if light_paper else secondary
    val_col = primary if light_paper else secondary
    bars_html = ""
    for i, r in enumerate(rows[:4]):
        if isinstance(r, dict):
            lbl = _esc(r.get("label") or r.get("name") or f"Veri {i+1}")
            val = _esc(r.get("value") or "")
            raw_pct = r.get("pct") or r.get("percent") or 72
            try:
                pct = max(16, min(100, int(str(raw_pct).replace("%", "").strip() or 72)))
            except ValueError:
                pct = 72
        else:
            lbl = _esc(str(r))
            val = ""
            pct = max(40, 88 - i * 14)
        bars_html += f"""
        <div style="margin-bottom:36px;">
          <div style="display:flex; justify-content:space-between; align-items:baseline; margin-bottom:12px;">
            <span style="font-size:30px; font-weight:700;">{lbl}</span>
            <span class="mono" style="font-size:32px; font-weight:800; color:{val_col};">{val}</span>
          </div>
          <div style="width:100%; height:18px; background:{bar_bg};">
            <div style="width:{pct}%; height:100%; background:{bar_fill};"></div>
          </div>
        </div>
        """
    return f"""
    <div class="stage">
      <div class="kicker-row">
        <span class="kicker-accent">SOCCERPAI / VERİ MASASI</span>
        <span>{_esc(club_name)} // 0{idx + 1}</span>
      </div>
      <div class="serif-display" style="font-size:52px; margin-bottom:44px;">{title}</div>
      <div class="plate">
        {bars_html}
      </div>
    </div>
    """


def _render_vs_compare(data: dict, primary: str, secondary: str, club_name: str, idx: int) -> str:
    left_name = _esc(data.get("left_name") or "TARAF A")
    left_val = _esc(data.get("left_val") or "AVANTAJ")
    right_name = _esc(data.get("right_name") or "TARAF B")
    right_val = _esc(data.get("right_val") or "RAKİP")
    subtitle = _esc(data.get("subtitle") or "KARŞILAŞTIRMA")
    return f"""
    <div class="stage">
      <div class="kicker-row">
        <span class="kicker-accent">{subtitle}</span>
        <span>{_esc(club_name)} // 0{idx + 1}</span>
      </div>
      <div style="display:grid; grid-template-columns:1fr 1fr; border-top:3px solid #F4F1EA; border-bottom:3px solid #F4F1EA;">
        <div style="padding:64px 30px; border-right:1px solid #282D38; background:#15181F;">
          <div class="mono" style="font-size:20px; color:#8E95A4; margin-bottom:16px;">01 / TARAF</div>
          <div class="serif-display" style="font-size:44px; margin-bottom:32px;">{left_name}</div>
          <div class="mono" style="font-size:56px; font-weight:800; color:{secondary};">{left_val}</div>
        </div>
        <div style="padding:64px 30px; background:#0E1014;">
          <div class="mono" style="font-size:20px; color:#8E95A4; margin-bottom:16px;">02 / TARAF</div>
          <div class="serif-display" style="font-size:44px; margin-bottom:32px;">{right_name}</div>
          <div class="mono" style="font-size:56px; font-weight:800; color:#F4F1EA;">{right_val}</div>
        </div>
      </div>
    </div>
    """


def _render_timeline(data: dict, primary: str, secondary: str, club_name: str, idx: int) -> str:
    title = _esc(data.get("title") or "KRİTİK SÜREÇ")
    steps = data.get("steps") or []
    if not isinstance(steps, list) or not steps:
        steps = [
            {"tag": "01", "text": "İlk temas ve resmi teklif masada"},
            {"tag": "02", "text": "Teknik heyet raporu onaylandı"},
            {"tag": "03", "text": "Son karar bu hafta açıklanıyor"},
        ]
    items_html = ""
    for i, st in enumerate(steps[:4], start=1):
        if isinstance(st, dict):
            tag = _esc(st.get("tag") or f"0{i}")
            txt = _esc(st.get("text") or st.get("label") or "")
        else:
            tag = f"0{i}"
            txt = _esc(str(st))
        items_html += f"""
        <div style="display:flex; gap:26px; align-items:baseline; padding:26px 0; border-bottom:1px solid #282D38;">
          <div class="mono" style="min-width:140px; font-size:24px; font-weight:800; color:{secondary};">{tag}</div>
          <div style="font-size:32px; font-weight:600; line-height:1.32; color:#F4F1EA;">{txt}</div>
        </div>
        """
    return f"""
    <div class="stage">
      <div class="kicker-row">
        <span class="kicker-accent">KRONOLOJİ</span>
        <span>{_esc(club_name)} // 0{idx + 1}</span>
      </div>
      <div class="serif-display" style="font-size:52px; margin-bottom:28px;">{title}</div>
      <div style="border-top:2px solid #F4F1EA;">{items_html}</div>
    </div>
    """


def _render_career_journey(data: dict, primary: str, secondary: str, club_name: str, idx: int) -> str:
    title = _esc(data.get("title") or "KARİYER DOSYASI")
    stops = data.get("stops") or []
    if not isinstance(stops, list) or not stops:
        stops = [
            {"year": "BAŞLANGIÇ", "club": "AVRUPA ÇIKIŞI", "note": "İlk büyük sıçrama"},
            {"year": "SÜPER LİG", "club": club_name, "note": "Tribünlerin hafızasına kazındı"},
            {"year": "SONRA", "club": "YENİ LİGLER", "note": "Ayrılık sonrası macera"},
            {"year": "ŞİMDİ", "club": "2026 GÜNCEL", "note": "Futbol sonrası yeni rol"},
        ]
    yr_col = primary if primary not in ("#111317", "#0A1F44") else "#B91C1C"
    rows_html = ""
    for i, st in enumerate(stops[:5], start=1):
        if isinstance(st, dict):
            yr = _esc(st.get("year") or st.get("period") or f"0{i}")
            clb = _esc(st.get("club") or st.get("team") or "")
            note = _esc(st.get("note") or st.get("text") or "")
        else:
            yr = f"0{i}"
            clb = _esc(str(st))
            note = ""
        rows_html += f"""
        <div style="display:flex; gap:26px; align-items:flex-start; padding:24px 0; border-bottom:1px solid #C7C0B2;">
          <div class="mono" style="min-width:155px; font-size:24px; font-weight:800; color:{yr_col}; padding-top:6px;">{yr}</div>
          <div style="flex:1;">
            <div class="serif-display" style="font-size:36px; margin-bottom:6px;">{clb}</div>
            <div style="font-size:25px; color:#595E69; font-weight:600;">{note}</div>
          </div>
        </div>
        """
    return f"""
    <div class="stage">
      <div class="kicker-row">
        <span class="kicker-accent">ARŞİV DOSYASI</span>
        <span>SOCCERPAI // 0{idx + 1}</span>
      </div>
      <div class="serif-display" style="font-size:52px; margin-bottom:24px;">{title}</div>
      <div style="border-top:3px solid #111318;">{rows_html}</div>
    </div>
    """


def _render_where_now(data: dict, primary: str, secondary: str, club_name: str, idx: int) -> str:
    player = _esc(data.get("player") or club_name)
    headline = _esc(data.get("headline") or "ŞİMDİ NE YAPIYOR?")
    status = _esc(data.get("status") or "Güncel kariyerine yeni rolünde devam ediyor.")
    year_badge = _esc(data.get("year") or "2026 GÜNCEL")
    return f"""
    <div class="stage">
      <div class="kicker-row">
        <span class="kicker-accent">ŞİMDİ NE YAPIYOR? · {year_badge}</span>
        <span>0{idx + 1} / 09</span>
      </div>
      <div class="mono" style="font-size:26px; font-weight:800; color:{secondary}; margin-bottom:20px;">{player}</div>
      <div class="serif-display" style="font-size:74px; line-height:1.08; margin-bottom:28px;">{headline}</div>
      <div class="accent-bar"></div>
      <div class="plate" style="padding:36px 36px;">
        <div style="font-size:34px; font-weight:600; line-height:1.38; color:#F4F1EA;">{status}</div>
      </div>
    </div>
    """


def _render_poll_debate(data: dict, primary: str, secondary: str, club_name: str, idx: int) -> str:
    question = _esc(data.get("question") or "SENİN KARARIN NE?")
    opt_a = _esc(data.get("option_a") or "EFSANE")
    opt_b = _esc(data.get("option_b") or "BEKLENTİNİN ALTINDA")
    return f"""
    <div class="stage">
      <div class="kicker-row">
        <span class="kicker-accent">TRİBÜN KARARI</span>
        <span>YORUMDA SEÇ // 0{idx + 1}</span>
      </div>
      <div class="serif-display" style="font-size:54px; line-height:1.15; margin-bottom:44px;">{question}</div>
      <div style="display:flex; flex-direction:column; gap:20px;">
        <div style="display:flex; align-items:center; gap:24px; padding:28px 30px; background:#15181F; border:1px solid #282D38; border-left:8px solid {secondary};">
          <span class="mono" style="font-size:34px; font-weight:900; color:{secondary};">A</span>
          <span style="font-size:36px; font-weight:800; color:#F4F1EA;">{opt_a}</span>
        </div>
        <div style="display:flex; align-items:center; gap:24px; padding:28px 30px; background:#15181F; border:1px solid #282D38; border-left:8px solid #F4F1EA;">
          <span class="mono" style="font-size:34px; font-weight:900; color:#8E95A4;">B</span>
          <span style="font-size:36px; font-weight:800; color:#F4F1EA;">{opt_b}</span>
        </div>
      </div>
      <div class="mono" style="margin-top:36px; font-size:24px; font-weight:700; color:{secondary};">TARAFINI SEÇ · YORUMDA YAZ →</div>
    </div>
    """


def _render_form_dots(form_str: str) -> str:
    colors = {"G": "#16A34A", "W": "#16A34A", "B": "#64748B", "D": "#64748B", "M": "#DC2626", "L": "#DC2626"}
    labels = {"G": "G", "W": "G", "B": "B", "D": "B", "M": "M", "L": "M"}
    chars = [ch for ch in str(form_str or "").upper() if ch in colors][-5:]
    if not chars:
        return '<span class="mono" style="font-size:20px; color:#8E95A4;">VERİ YOK</span>'
    dots = []
    for ch in chars:
        dots.append(
            f'<span class="mono" style="display:inline-flex; align-items:center; justify-content:center; '
            f'width:44px; height:44px; background:{colors[ch]}; color:#F4F1EA; font-size:22px; font-weight:900;">{labels[ch]}</span>'
        )
    return '<div style="display:flex; gap:8px;">' + "".join(dots) + "</div>"


def _render_match_scorebug(data: dict, primary: str, secondary: str, club_name: str, idx: int) -> str:
    home_abbr = _esc(data.get("home_abbr") or "EV")
    away_abbr = _esc(data.get("away_abbr") or "DEP")
    home_name = _esc(data.get("home_name") or home_abbr)
    away_name = _esc(data.get("away_name") or away_abbr)
    kickoff = _esc(data.get("kickoff") or "20:00 TSİ")
    headline = _esc(data.get("headline") or f"{home_name} - {away_name}")
    home_form = _render_form_dots(data.get("home_form") or "")
    away_form = _render_form_dots(data.get("away_form") or "")
    home_rec = _esc(data.get("home_record") or "")
    away_rec = _esc(data.get("away_record") or "")
    return f"""
    <div class="stage">
      <div class="kicker-row">
        <span class="kicker-accent">MAÇ ÖNÜ YAYIN · {kickoff}</span>
        <span>SOCCERPAI // 0{idx + 1}</span>
      </div>
      <div style="display:flex; align-items:center; justify-content:space-between; background:#15181F; border:2px solid #282D38; border-top:6px solid {secondary}; padding:32px 34px; margin-bottom:28px;">
        <div style="flex:1; text-align:left;">
          <div class="serif-display" style="font-size:74px; color:#F4F1EA;">{home_abbr}</div>
          <div class="mono" style="font-size:20px; color:#8E95A4; margin-top:6px;">{home_name}</div>
        </div>
        <div style="text-align:center; padding:0 24px;">
          <div class="mono" style="font-size:22px; color:{secondary}; font-weight:900;">{kickoff}</div>
          <div class="serif-display" style="font-size:44px; color:#8E95A4; margin-top:4px;">VS</div>
        </div>
        <div style="flex:1; text-align:right;">
          <div class="serif-display" style="font-size:74px; color:{secondary};">{away_abbr}</div>
          <div class="mono" style="font-size:20px; color:#8E95A4; margin-top:6px;">{away_name}</div>
        </div>
      </div>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:18px; margin-bottom:32px;">
        <div style="background:#15181F; border:1px solid #282D38; padding:22px 24px;">
          <div class="mono" style="font-size:18px; color:#8E95A4; margin-bottom:14px;">{home_abbr} SON 5 MAÇ {('· ' + home_rec) if home_rec else ''}</div>
          {home_form}
        </div>
        <div style="background:#15181F; border:1px solid #282D38; padding:22px 24px;">
          <div class="mono" style="font-size:18px; color:#8E95A4; margin-bottom:14px;">{away_abbr} SON 5 MAÇ {('· ' + away_rec) if away_rec else ''}</div>
          {away_form}
        </div>
      </div>
      <div class="serif-display" style="font-size:52px; line-height:1.15;">{headline}</div>
    </div>
    """


def _render_score_predict(data: dict, primary: str, secondary: str, club_name: str, idx: int) -> str:
    home_abbr = _esc(data.get("home_abbr") or "EV")
    away_abbr = _esc(data.get("away_abbr") or "DEP")
    question = _esc(data.get("question") or "BU AKŞAM SKOR NE OLUR?")
    return f"""
    <div class="stage">
      <div class="kicker-row">
        <span class="kicker-accent">SKOR TAHMİNİ</span>
        <span>YORUMDA BİL // 0{idx + 1}</span>
      </div>
      <div class="serif-display" style="font-size:52px; line-height:1.15; margin-bottom:40px;">{question}</div>
      <div style="display:flex; align-items:center; justify-content:space-between; background:#15181F; border:2px solid #282D38; border-left:8px solid {secondary}; padding:42px 38px;">
        <div class="serif-display" style="font-size:72px; color:#F4F1EA;">{home_abbr}</div>
        <div style="display:flex; align-items:center; gap:20px;">
          <div class="mono" style="width:96px; height:108px; display:flex; align-items:center; justify-content:center; background:#0E1014; border:2px solid {secondary}; font-size:64px; font-weight:900; color:{secondary};">?</div>
          <div class="serif-display" style="font-size:56px; color:#8E95A4;">-</div>
          <div class="mono" style="width:96px; height:108px; display:flex; align-items:center; justify-content:center; background:#0E1014; border:2px solid #F4F1EA; font-size:64px; font-weight:900; color:#F4F1EA;">?</div>
        </div>
        <div class="serif-display" style="font-size:72px; color:{secondary};">{away_abbr}</div>
      </div>
      <div class="mono" style="margin-top:36px; font-size:24px; font-weight:700; color:{secondary};">SKORUNU YORUMA YAZ · BİLENİ KALPLİYORUZ →</div>
    </div>
    """


def _render_outro_cta(primary: str, secondary: str) -> str:
    return f"""
    <div class="stage">
      <div class="kicker-row">
        <span class="kicker-accent">GÜNLÜK FUTBOL ARŞİVİ</span>
        <span>@SOCCERPAITR</span>
      </div>
      <div class="serif-display" style="font-size:108px; letter-spacing:-3px; margin-bottom:20px;">
        SOCCER<span style="color:{secondary};">PAI</span>
      </div>
      <div style="font-size:34px; color:#8E95A4; line-height:1.35; margin-bottom:44px; max-width:860px;">
        Süper Lig gündemi, 2D taktik analizler ve unutulmayan yıldızların güncel hikayeleri.
      </div>
      <div style="display:inline-flex; align-items:center; gap:22px; padding:24px 36px;
        border:2px solid #F4F1EA; background:#15181F; width:fit-content;">
        <span class="mono" style="font-size:28px; font-weight:800; color:#F4F1EA;">ABONE OL &amp; TAKİP ET</span>
        <span class="mono" style="font-size:28px; font-weight:800; color:{secondary};">@SOCCERPAITR</span>
      </div>
    </div>
    """


def render_broadcast_frames(scene_specs: list[dict], club_key: str, work_dir: Path) -> list[Path]:
    """
    Playwright Chromium ile 1080x1920 insan eli değmiş editoryal spor dergisi
    ve 2D taktik tahtası karelerini üretir.
    """
    primary, secondary, _, club_name = CLUB_THEMES.get(club_key, CLUB_THEMES["default"])
    out_paths: list[Path] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        try:
            for idx, spec in enumerate(scene_specs):
                layout = str(spec.get("layout") or "hero_stat").strip().lower()
                data = spec.get("visual_data") or {}
                if not isinstance(data, dict):
                    data = {}

                # Arşiv kağıdı (açık mat krem) sadece career_journey ve stat_bars'ta ritmik kontrast yaratır
                light_paper = layout in ("career_journey", "stat_bars")
                css = _editorial_css(primary, secondary, light_paper=light_paper)

                if idx == len(scene_specs) - 1 or layout == "outro_cta":
                    inner = _render_outro_cta(primary, secondary)
                elif layout == "pitch_lineup":
                    inner = _render_pitch_lineup(data, primary, secondary, club_name, idx)
                elif layout == "stat_bars":
                    inner = _render_stat_bars(data, primary, secondary, club_name, idx, light_paper=True)
                elif layout == "vs_compare":
                    inner = _render_vs_compare(data, primary, secondary, club_name, idx)
                elif layout == "timeline":
                    inner = _render_timeline(data, primary, secondary, club_name, idx)
                elif layout == "career_journey":
                    inner = _render_career_journey(data, primary, secondary, club_name, idx)
                elif layout == "where_now":
                    inner = _render_where_now(data, primary, secondary, club_name, idx)
                elif layout == "match_scorebug":
                    inner = _render_match_scorebug(data, primary, secondary, club_name, idx)
                elif layout == "score_predict":
                    inner = _render_score_predict(data, primary, secondary, club_name, idx)
                elif layout == "poll_debate":
                    inner = _render_poll_debate(data, primary, secondary, club_name, idx)
                else:
                    inner = _render_hero_stat(data, primary, secondary, club_name, idx)

                doc = f"""<!doctype html>
                <html lang="tr"><head><meta charset="utf-8"><style>{css}</style></head>
                <body><div class="grain"></div>{inner}</body></html>"""

                out_png = work_dir / f"broadcast_{idx:02d}.png"
                page.set_content(doc, wait_until="load")
                page.screenshot(path=str(out_png))
                out_paths.append(out_png)
        finally:
            browser.close()

    logger.info("Playwright ile %d adet editoryal spor dergisi karesi üretildi.", len(out_paths))
    return out_paths
