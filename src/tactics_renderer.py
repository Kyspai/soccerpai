"""
SoccerPai — %100 Telifsiz 2D Futbol Yayın & Taktik Tahtası Görsel Motoru

Playwright Headless Chromium ile 1080x1920 9:16 yayın kalitesinde 8 farklı
futbol infografik / taktik tahtası sahnesi üretir:
- hero_stat      : Dev metrik & son dakika kulüp spotlight kartı
- pitch_lineup   : 2D yeşil çim futbol sahası üstünde 4-2-3-1 / 4-3-3 kadro dizilişi
- stat_bars      : Transfer / performans istatistik çubukları
- vs_compare     : A vs B oyuncu / takım karşılaştırma kartı
- timeline       : Maç / transfer kırılma anları zaman çizelgesi
- tactical_focus : 3 maddeli teknik/taktik analiz kartı
- poll_debate    : Yorum savaşı başlatan A mı B mi anket kartı
- outro_cta      : SoccerPai marka kapanış & abone/takip kartı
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


def _base_css(primary: str, secondary: str, accent: str) -> str:
    return f"""
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      width: 1080px; height: 1920px; overflow: hidden;
      font-family: 'DejaVu Sans', system-ui, sans-serif;
      background:
        radial-gradient(circle at 50% 28%, {primary}88 0%, #070B14 62%),
        linear-gradient(180deg, #070B14 0%, #0B1222 50%, #060911 100%);
      color: #F8FAFC;
      position: relative;
    }}
    .grid-bg {{
      position: absolute; inset: 0;
      background-image:
        linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px);
      background-size: 64px 64px;
    }}
    .safe-stage {{
      position: absolute;
      top: 330px; bottom: 470px; left: 64px; right: 64px;
      display: flex; flex-direction: column; justify-content: center; align-items: center;
    }}
    .club-pill {{
      display: inline-flex; align-items: center; gap: 14px;
      padding: 12px 28px; border-radius: 999px;
      background: rgba(10, 16, 30, 0.85);
      border: 2px solid {secondary};
      font-size: 28px; font-weight: 800; letter-spacing: 3px;
      color: {secondary}; text-transform: uppercase;
      margin-bottom: 34px;
      box-shadow: 0 0 28px {primary}99;
    }}
    .dot {{
      width: 14px; height: 14px; border-radius: 50%;
      background: {accent}; box-shadow: 0 0 14px {accent};
    }}
    .glass-card {{
      width: 100%;
      background: rgba(12, 19, 36, 0.84);
      border: 2px solid rgba(255,255,255,0.14);
      border-top: 6px solid {secondary};
      border-radius: 34px;
      padding: 46px 42px;
      box-shadow: 0 28px 70px rgba(0,0,0,0.65);
    }}
    """


def _render_hero_stat(data: dict, primary: str, secondary: str, accent: str, club_name: str) -> str:
    metric = _esc(data.get("metric") or "SON DAKİKA")
    label = _esc(data.get("label") or club_name)
    sub = _esc(data.get("sub") or "SÜPER LİG GÜNDEMİ")
    return f"""
    <div class="safe-stage">
      <div class="club-pill"><span class="dot"></span>{_esc(club_name)}</div>
      <div class="glass-card" style="text-align:center; padding: 72px 44px;">
        <div style="font-size:32px; letter-spacing:4px; color:#94A3B8; font-weight:700; text-transform:uppercase; margin-bottom:24px;">{sub}</div>
        <div style="font-size:126px; font-weight:900; line-height:1.05; color:{secondary}; text-shadow:0 0 42px {primary}; margin-bottom:28px;">{metric}</div>
        <div style="height:5px; width:180px; background:linear-gradient(90deg,{primary},{secondary}); margin:0 auto 28px; border-radius:99px;"></div>
        <div style="font-size:44px; font-weight:800; line-height:1.25; color:#FFFFFF;">{label}</div>
      </div>
    </div>
    """


def _clean_player_label(val: Any) -> str:
    txt = str(val or "").strip()
    if not txt or txt.lower() in ("none", "null", "unknown", "bilinmiyor", "?"):
        return ""
    return txt[:14].upper()


def _render_pitch_lineup(data: dict, primary: str, secondary: str, accent: str, club_name: str) -> str:
    """
    Sadece yapılandırılmış mevki anahtarlarıyla (gk, def[4], mid[2], att_mid[3], st) çalışır.
    Mevkiler karıştırılmaz; eksik/eksik kadrolu veride uydurma oyuncu basmak yerine timeline kartına düşer.
    """
    gk = _clean_player_label(data.get("gk"))
    def_line = [_clean_player_label(x) for x in (data.get("def") or []) if _clean_player_label(x)]
    mid_line = [_clean_player_label(x) for x in (data.get("mid") or []) if _clean_player_label(x)]
    att_mid = [_clean_player_label(x) for x in (data.get("att_mid") or []) if _clean_player_label(x)]
    st = _clean_player_label(data.get("st"))

    # Yapılandırılmış 11 kişi tam değilse ASLA pozisyon karıştırma veya placeholder koyma!
    if not gk or len(def_line) != 4 or len(mid_line) != 2 or len(att_mid) != 3 or not st:
        fallback_steps = data.get("fallback_steps")
        if isinstance(fallback_steps, list) and fallback_steps:
            return _render_timeline(
                {"title": data.get("title") or "KADRO & TAKTİK PLANI", "steps": fallback_steps},
                primary, secondary, accent, club_name,
            )
        return _render_hero_stat(
            {
                "metric": data.get("formation") or "KADRO",
                "label": data.get("title") or f"{club_name} TAKTİK ANALİZİ",
                "sub": "SAHA DİZİLİŞİ",
            },
            primary, secondary, accent, club_name,
        )

    formation = _esc(data.get("formation") or "4-2-3-1")
    # Her pozisyon kendi koordinatı ve mevki rozetiyle kilitli: (x%, y%, rozet, isim)
    positioned = [
        (50, 88, "KL", gk),
        (82, 71, "SB", def_line[0]),   # Sağ Bek
        (61, 74, "STP", def_line[1]),  # Sağ Stoper
        (39, 74, "STP", def_line[2]),  # Sol Stoper
        (18, 71, "SB", def_line[3]),   # Sol Bek
        (37, 54, "OS", mid_line[0]),   # Ön Libero / Merkez 1
        (63, 54, "OS", mid_line[1]),   # Ön Libero / Merkez 2
        (80, 35, "KNT", att_mid[0]),   # Sağ Kanat
        (50, 36, "10", att_mid[1]),    # On Numara
        (20, 35, "KNT", att_mid[2]),   # Sol Kanat
        (50, 16, "SNT", st),           # Santrafor
    ]

    nodes_html = ""
    for x, y, pos_badge, name in positioned:
        nodes_html += f"""
        <div style="position:absolute; left:{x}%; top:{y}%; transform:translate(-50%,-50%); text-align:center; width:175px;">
          <div style="width:56px; height:56px; margin:0 auto 6px; border-radius:50%;
            background:linear-gradient(135deg,{primary},{secondary});
            border:3px solid #FFFFFF; box-shadow:0 6px 18px rgba(0,0,0,0.65);
            display:flex; align-items:center; justify-content:center; font-weight:900; font-size:18px; color:#FFF;
            text-shadow:0 1px 4px rgba(0,0,0,0.8);">{_esc(pos_badge)}</div>
          <div style="background:rgba(7,11,20,0.92); border:1.5px solid {secondary}AA; border-radius:10px;
            padding:5px 8px; font-size:20px; font-weight:800; color:#FFFFFF; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{_esc(name)}</div>
        </div>
        """

    return f"""
    <div class="safe-stage">
      <div class="club-pill"><span class="dot"></span>{_esc(club_name)} · {formation}</div>
      <div style="position:relative; width:100%; height:930px; border-radius:32px; overflow:hidden;
        border:4px solid rgba(255,255,255,0.85);
        background: repeating-linear-gradient(180deg, #0D5C36 0px, #0D5C36 93px, #116B40 93px, #116B40 186px);
        box-shadow: 0 28px 70px rgba(0,0,0,0.7);">
        <!-- Saha çizgileri -->
        <div style="position:absolute; top:50%; left:0; right:0; height:3px; background:rgba(255,255,255,0.65);"></div>
        <div style="position:absolute; top:50%; left:50%; width:190px; height:190px; transform:translate(-50%,-50%); border:3px solid rgba(255,255,255,0.65); border-radius:50%;"></div>
        <div style="position:absolute; top:0; left:24%; right:24%; height:135px; border:3px solid rgba(255,255,255,0.65); border-top:none;"></div>
        <div style="position:absolute; bottom:0; left:24%; right:24%; height:135px; border:3px solid rgba(255,255,255,0.65); border-bottom:none;"></div>
        {nodes_html}
      </div>
    </div>
    """


def _render_stat_bars(data: dict, primary: str, secondary: str, accent: str, club_name: str) -> str:
    title = _esc(data.get("title") or "KRİTİK İSTATİSTİKLER")
    rows = data.get("items") or []
    if not isinstance(rows, list) or not rows:
        rows = [
            {"label": "Hücum Gücü", "value": "88%", "pct": 88},
            {"label": "Gol Beklentisi", "value": "2.4 xG", "pct": 78},
            {"label": "Kazanma İhtimali", "value": "64%", "pct": 64},
        ]
    bars_html = ""
    for i, r in enumerate(rows[:4]):
        if isinstance(r, dict):
            lbl = _esc(r.get("label") or "Veri")
            val = _esc(r.get("value") or "")
            try:
                pct = max(18, min(100, int(r.get("pct") or (85 - i * 12))))
            except (TypeError, ValueError):
                pct = max(25, 85 - i * 12)
        else:
            lbl = _esc(str(r))
            val = ""
            pct = max(25, 85 - i * 12)
        bars_html += f"""
        <div style="margin-bottom:34px;">
          <div style="display:flex; justify-content:space-between; font-size:32px; font-weight:800; margin-bottom:12px;">
            <span style="color:#E2E8F0;">{lbl}</span>
            <span style="color:{secondary};">{val}</span>
          </div>
          <div style="width:100%; height:30px; background:rgba(255,255,255,0.1); border-radius:999px; overflow:hidden;">
            <div style="width:{pct}%; height:100%; background:linear-gradient(90deg,{primary},{secondary}); border-radius:999px;"></div>
          </div>
        </div>
        """
    return f"""
    <div class="safe-stage">
      <div class="club-pill"><span class="dot"></span>{_esc(club_name)}</div>
      <div class="glass-card">
        <div style="font-size:40px; font-weight:900; color:#FFFFFF; margin-bottom:40px; letter-spacing:1px;">{title}</div>
        {bars_html}
      </div>
    </div>
    """


def _render_vs_compare(data: dict, primary: str, secondary: str, accent: str, club_name: str) -> str:
    left_name = _esc(data.get("left_name") or "TARAF A")
    left_val = _esc(data.get("left_val") or "AVANTAJ")
    right_name = _esc(data.get("right_name") or "TARAF B")
    right_val = _esc(data.get("right_val") or "RAKİP")
    subtitle = _esc(data.get("subtitle") or "KARŞILAŞTIRMA")
    return f"""
    <div class="safe-stage">
      <div class="club-pill"><span class="dot"></span>{subtitle}</div>
      <div style="width:100%; display:flex; align-items:stretch; gap:26px; position:relative;">
        <div class="glass-card" style="flex:1; text-align:center; padding:64px 28px; border-top-color:{secondary};">
          <div style="font-size:38px; font-weight:900; color:#FFFFFF; margin-bottom:26px;">{left_name}</div>
          <div style="font-size:58px; font-weight:900; color:{secondary};">{left_val}</div>
        </div>
        <div style="position:absolute; left:50%; top:50%; transform:translate(-50%,-50%);
          width:104px; height:104px; border-radius:50%; background:{accent}; color:#070B14;
          display:flex; align-items:center; justify-content:center; font-size:40px; font-weight:900;
          border:5px solid #070B14; box-shadow:0 0 36px {accent}; z-index:2;">VS</div>
        <div class="glass-card" style="flex:1; text-align:center; padding:64px 28px; border-top-color:#38BDF8;">
          <div style="font-size:38px; font-weight:900; color:#FFFFFF; margin-bottom:26px;">{right_name}</div>
          <div style="font-size:58px; font-weight:900; color:#38BDF8;">{right_val}</div>
        </div>
      </div>
    </div>
    """


def _render_timeline(data: dict, primary: str, secondary: str, accent: str, club_name: str) -> str:
    title = _esc(data.get("title") or "KRİTİK SÜREÇ")
    steps = data.get("steps") or []
    if not isinstance(steps, list) or not steps:
        steps = [
            {"tag": "ADIM 1", "text": "İlk temas ve resmi teklif masada"},
            {"tag": "ADIM 2", "text": "Teknik heyet raporu onaylandı"},
            {"tag": "ADIM 3", "text": "Son karar bu hafta açıklanıyor"},
        ]
    items_html = ""
    for i, st in enumerate(steps[:4]):
        if isinstance(st, dict):
            tag = _esc(st.get("tag") or f"ADIM {i + 1}")
            txt = _esc(st.get("text") or "")
        else:
            tag = f"ADIM {i + 1}"
            txt = _esc(str(st))
        items_html += f"""
        <div style="display:flex; gap:24px; align-items:flex-start; margin-bottom:34px;">
          <div style="min-width:150px; padding:12px 16px; border-radius:14px; background:{primary};
            border:2px solid {secondary}; text-align:center; font-size:24px; font-weight:900; color:#FFF;">{tag}</div>
          <div style="font-size:32px; font-weight:700; line-height:1.3; color:#F1F5F9; padding-top:4px;">{txt}</div>
        </div>
        """
    return f"""
    <div class="safe-stage">
      <div class="club-pill"><span class="dot"></span>{_esc(club_name)}</div>
      <div class="glass-card">
        <div style="font-size:40px; font-weight:900; color:{secondary}; margin-bottom:38px;">{title}</div>
        {items_html}
      </div>
    </div>
    """


def _render_career_journey(data: dict, primary: str, secondary: str, accent: str, club_name: str) -> str:
    title = _esc(data.get("title") or "KARİYER YOLCULUĞU")
    stops = data.get("stops") or []
    if not isinstance(stops, list) or not stops:
        stops = [
            {"year": "BAŞLANGIÇ", "club": "AVRUPA ÇIKIŞI", "note": "İlk büyük sıçrama"},
            {"year": "SÜPER LİG", "club": club_name, "note": "Taraftarın hafızasına kazındı"},
            {"year": "SONRA", "club": "YENİ MACERA", "note": "Farklı ligler ve deneyimler"},
            {"year": "ŞİMDİ", "club": "GÜNCEL DURUM", "note": "Futbol sonrası yeni hayat"},
        ]
    nodes_html = ""
    for i, st in enumerate(stops[:5]):
        if isinstance(st, dict):
            yr = _esc(st.get("year") or "DÖNEM")
            clb = _esc(st.get("club") or "")
            note = _esc(st.get("note") or "")
        else:
            yr = f"DURAK {i + 1}"
            clb = _esc(str(st))
            note = ""
        arrow = "" if i == len(stops[:5]) - 1 else f'<div style="text-align:center; font-size:28px; color:{accent}; margin:6px 0;">▼</div>'
        nodes_html += f"""
        <div style="display:flex; align-items:center; gap:22px; background:rgba(15,23,42,0.88);
          border:2px solid {secondary}88; border-radius:20px; padding:18px 24px;">
          <div style="min-width:140px; padding:10px 14px; border-radius:12px;
            background:linear-gradient(135deg,{primary},{secondary}); color:#FFFFFF;
            font-size:24px; font-weight:900; text-align:center; text-shadow:0 2px 6px rgba(0,0,0,0.6);">{yr}</div>
          <div style="flex:1;">
            <div style="font-size:32px; font-weight:900; color:#FFFFFF;">{clb}</div>
            <div style="font-size:24px; font-weight:600; color:#CBD5E1; margin-top:4px;">{note}</div>
          </div>
        </div>
        {arrow}
        """
    return f"""
    <div class="safe-stage">
      <div class="club-pill"><span class="dot"></span>{title}</div>
      <div class="glass-card" style="padding:36px 34px;">
        {nodes_html}
      </div>
    </div>
    """


def _render_where_now(data: dict, primary: str, secondary: str, accent: str, club_name: str) -> str:
    player = _esc(data.get("player") or club_name)
    headline = _esc(data.get("headline") or "ŞİMDİ NE YAPIYOR?")
    status = _esc(data.get("status") or "Güncel kariyerine yeni rolünde devam ediyor.")
    year_badge = _esc(data.get("year") or "2026 GÜNCEL")
    return f"""
    <div class="safe-stage">
      <div class="club-pill"><span class="dot"></span>ŞİMDİ NE YAPIYOR? · {year_badge}</div>
      <div class="glass-card" style="text-align:center; padding:66px 42px; border-top:8px solid {accent};
        background:radial-gradient(circle at 50% 0%, {primary}99 0%, rgba(10,16,30,0.92) 70%);">
        <div style="display:inline-block; padding:10px 26px; border-radius:999px; background:{accent}; color:#070B14;
          font-size:26px; font-weight:900; letter-spacing:2px; margin-bottom:28px;">{player}</div>
        <div style="font-size:66px; font-weight:900; line-height:1.12; color:{secondary};
          text-shadow:0 0 38px {primary}; margin-bottom:30px;">{headline}</div>
        <div style="height:5px; width:180px; background:linear-gradient(90deg,{primary},{accent}); margin:0 auto 30px; border-radius:99px;"></div>
        <div style="font-size:36px; font-weight:700; line-height:1.35; color:#F8FAFC;">{status}</div>
      </div>
    </div>
    """


def _render_poll_debate(data: dict, primary: str, secondary: str, accent: str, club_name: str) -> str:
    question = _esc(data.get("question") or "SENİN TERCİHİN HANGİSİ?")
    opt_a = _esc(data.get("option_a") or "EVET / DOĞRU")
    opt_b = _esc(data.get("option_b") or "HAYIR / YANLIŞ")
    return f"""
    <div class="safe-stage">
      <div class="club-pill"><span class="dot"></span>TARAFTAR ANKETİ</div>
      <div class="glass-card" style="text-align:center;">
        <div style="font-size:44px; font-weight:900; line-height:1.25; color:#FFFFFF; margin-bottom:44px;">{question}</div>
        <div style="display:flex; flex-direction:column; gap:26px;">
          <div style="padding:30px 32px; border-radius:24px; background:linear-gradient(90deg,{primary}DD,{primary}66);
            border:3px solid {secondary}; font-size:38px; font-weight:900; color:#FFFFFF;">A) {opt_a}</div>
          <div style="padding:30px 32px; border-radius:24px; background:rgba(30,41,59,0.9);
            border:3px solid #38BDF8; font-size:38px; font-weight:900; color:#FFFFFF;">B) {opt_b}</div>
        </div>
        <div style="margin-top:38px; font-size:30px; font-weight:800; color:{accent}; letter-spacing:2px;">YORUMLARA YAZ 👇</div>
      </div>
    </div>
    """


def _render_outro_cta(primary: str, secondary: str, accent: str) -> str:
    return f"""
    <div class="safe-stage">
      <div class="glass-card" style="text-align:center; padding:74px 44px; border-top:8px solid #10B981;">
        <div style="width:150px; height:150px; margin:0 auto 30px; border-radius:50%;
          background:linear-gradient(135deg,#064E3B,#10B981); border:5px solid #F59E0B;
          display:flex; align-items:center; justify-content:center; font-size:74px;
          box-shadow:0 0 50px rgba(16,185,129,0.65);">⚽</div>
        <div style="font-size:84px; font-weight:900; letter-spacing:3px; color:#FFFFFF; margin-bottom:14px;">SOCCER<span style="color:#10B981;">PAI</span></div>
        <div style="font-size:34px; font-weight:700; color:#94A3B8; margin-bottom:44px;">@SoccerPai · TÜRK FUTBOLU 40 SANİYEDE</div>
        <div style="display:inline-block; padding:22px 54px; border-radius:999px;
          background:linear-gradient(90deg,#10B981,#059669); color:#FFFFFF;
          font-size:36px; font-weight:900; letter-spacing:2px; box-shadow:0 12px 35px rgba(16,185,129,0.5);">
          ABONE OL &amp; TAKİP ET ⚡
        </div>
      </div>
    </div>
    """


def render_broadcast_frames(scene_specs: list[dict], club_key: str, work_dir: Path) -> list[Path]:
    """
    Tek bir Playwright Chromium oturumunda tüm 2D futbol yayın/taktik kartlarını
    1080x1920 PNG olarak saniyeler içinde render eder.
    """
    primary, secondary, accent, club_name = CLUB_THEMES.get(club_key, CLUB_THEMES["default"])
    base_css = _base_css(primary, secondary, accent)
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

                if idx == len(scene_specs) - 1 or layout == "outro_cta":
                    inner = _render_outro_cta(primary, secondary, accent)
                elif layout == "pitch_lineup":
                    inner = _render_pitch_lineup(data, primary, secondary, accent, club_name)
                elif layout == "stat_bars":
                    inner = _render_stat_bars(data, primary, secondary, accent, club_name)
                elif layout == "vs_compare":
                    inner = _render_vs_compare(data, primary, secondary, accent, club_name)
                elif layout == "timeline":
                    inner = _render_timeline(data, primary, secondary, accent, club_name)
                elif layout == "career_journey":
                    inner = _render_career_journey(data, primary, secondary, accent, club_name)
                elif layout == "where_now":
                    inner = _render_where_now(data, primary, secondary, accent, club_name)
                elif layout == "poll_debate":
                    inner = _render_poll_debate(data, primary, secondary, accent, club_name)
                else:
                    inner = _render_hero_stat(data, primary, secondary, accent, club_name)

                doc = f"""<!doctype html>
                <html lang="tr"><head><meta charset="utf-8"><style>{base_css}</style></head>
                <body><div class="grid-bg"></div>{inner}</body></html>"""

                out_png = work_dir / f"broadcast_{idx:02d}.png"
                page.set_content(doc, wait_until="load")
                page.screenshot(path=str(out_png))
                out_paths.append(out_png)
        finally:
            browser.close()

    logger.info("Playwright ile %d adet 1080x1920 telifsiz futbol yayın karesi üretildi.", len(out_paths))
    return out_paths
