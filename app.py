import re
import pandas as pd
import streamlit as st

st.set_page_config(page_title="SA Racing Formgrids Model v16", page_icon="🏇", layout="wide")

st.title("🏇 SA Racing Formgrids Analyzer (v16)")
st.caption("Calibrated for Formgrids (% desc | 3 months | Immediate + subsequent | Wins & 2nds)")

if "paste_box_v16" not in st.session_state:
    st.session_state["paste_box_v16"] = ""

with st.sidebar:
    st.header("⚙️ Model Weights (v16)")
    w_formline = st.slider("Formline Winners Weight", 1.0, 5.0, 2.8, 0.1)
    w_lbh = st.slider("Avg LBH Penalty", 0.1, 2.5, 0.95, 0.05)
    w_pos_gain = st.slider("Positional Gain Bonus", 0.0, 3.0, 1.2, 0.1)
    w_rating = st.slider("Merit/Speed Rating Weight", 0.0, 1.5, 0.35, 0.05)
    st.markdown("---")
    st.markdown("**Formgrids Setup:**\n- Formlines: `% (descending)`\n- Period: `3 months`\n- Runs: `Immediate plus subsequent`\n- Places: `Wins & 2nds`")

def parse_formgrids_text(raw_text):
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    runners = []
    current_runner = None

    runner_header_pattern = re.compile(
        r"^(\d{1,2})\s+(?:[\(\[]?(\d{1,2})[\)\]]?\s+)?([A-Z][A-Za-z0-9'\-\s\.]{1,28}?)(?:\s+[\(\[]?(\d{1,2})[\)\]]?)?\s+(\d{2}\.\d|\d{2})\b"
    )
    pct_pattern = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%")
    lbh_pattern = re.compile(r"\b(\d{1,2}\.\d{1,2})\b")
    pos_pattern = re.compile(r"\b(\d{1,2})\s*[-/]\s*(\d{1,2})\b")
    dist_pattern = re.compile(r"\b(800|1000|1100|1160|1200|1400|1450|1500|1600|1700|1800|1900|2000|2200|2400|2600|2800|3000|3200)\b")

    for line in lines:
        header_match = runner_header_pattern.match(line)
        if header_match:
            if current_runner:
                runners.append(current_runner)
            no = int(header_match.group(1))
            draw_before = header_match.group(2)
            name = header_match.group(3).strip()
            draw_after = header_match.group(4)
            draw = int(draw_before) if draw_before else (int(draw_after) if draw_after else 0)
            weight = float(header_match.group(5))
            pcts = [float(x) for x in pct_pattern.findall(line)]
            current_runner = {
                "No": no,
                "Horse": name,
                "Draw": draw,
                "Weight": weight,
                "Formline_Pcts": pcts,
                "Adj_LBHs": [],
                "Pos_Gains": [],
                "Ratings": [],
                "Raw_Lines": [line]
            }
            continue

        if current_runner:
            current_runner["Raw_Lines"].append(line)
            if current_runner["Draw"] == 0:
                draw_line_match = re.search(r"\b(?:Draw|Dr|D)\s*[:\-]?\s*(\d{1,2})\b", line, re.IGNORECASE)
                if draw_line_match:
                    current_runner["Draw"] = int(draw_line_match.group(1))

            pcts = [float(x) for x in pct_pattern.findall(line)]
            if pcts:
                current_runner["Formline_Pcts"].extend(pcts)

            dist_match = dist_pattern.search(line)
            dist = int(dist_match.group(1)) if dist_match else 1200

            pos_match = pos_pattern.search(line)
            if pos_match:
                start_pos = int(pos_match.group(1))
                finish_pos = int(pos_match.group(2))
                if 1 <= start_pos <= 20 and 1 <= finish_pos <= 20:
                    current_runner["Pos_Gains"].append(start_pos - finish_pos)

            lbh_vals = [float(x) for x in lbh_pattern.findall(line)]
            valid_lbhs = [v for v in lbh_vals if 0.0 <= v <= 25.0]
            if valid_lbhs:
                raw_lbh = valid_lbhs[0]
                dist_factor = 1200.0 / max(dist, 800)
                adj_lbh = raw_lbh * dist_factor
                current_runner["Adj_LBHs"].append(adj_lbh)

            nums = [int(n) for n in re.findall(r"\b(\d{2,3})\b", line)]
            ratings = [n for n in nums if 55 <= n <= 135 and n not in (800, 1000, 1100, 1160, 1200)]
            if ratings:
                current_runner["Ratings"].append(max(ratings))

    if current_runner:
        runners.append(current_runner)

    return runners

def score_runners(runners):
    scored = []
    for r in runners:
        pcts = r["Formline_Pcts"][:4]
        avg_formline = sum(pcts) / len(pcts) if pcts else 0.0

        lbhs = r["Adj_LBHs"][:4]
        avg_lbh = sum(lbhs) / len(lbhs) if lbhs else 6.5

        gains = r["Pos_Gains"][:4]
        avg_gain = sum(gains) / len(gains) if gains else 0.0

        ratings = r["Ratings"][:4]
        avg_rating = sum(ratings) / len(ratings) if ratings else 75.0

        draw_bonus = 1.2 if 1 <= r["Draw"] <= 5 else (-0.8 if r["Draw"] >= 12 else 0.0)

        raw_score = (
            (avg_formline * w_formline)
            - (avg_lbh * w_lbh * 5.0)
            + (avg_gain * w_pos_gain * 2.5)
            + ((avg_rating - 70.0) * w_rating)
            + draw_bonus
        )

        badge = ""
        if avg_formline >= 18.0 and avg_lbh <= 3.5:
            badge = "🔥 Top Contender"
        elif avg_formline >= 15.0 and avg_gain >= 2.0:
            badge = "💎 Value / Roughie"
        elif avg_gain >= 3.5:
            badge = "⚡ Late Finisher"

        scored.append({
            "No": r["No"],
            "Horse": r["Horse"],
            "Draw": r["Draw"],
            "Formline %": round(avg_formline, 1),
            "Adj LBH": round(avg_lbh, 2),
            "Pos Gain": round(avg_gain, 1),
            "Rating": round(avg_rating, 1),
            "Score": round(raw_score, 2),
            "Alert": badge
        })

    df = pd.DataFrame(scored)
    if not df.empty:
        df = df.sort_values(by="Score", ascending=False).reset_index(drop=True)
        df.index = df.index + 1
    return df

col1, col2 = st.columns([3, 1])
with col1:
    analyze_clicked = st.button("🚀 Analyze Race Card (v16)", type="primary", use_container_width=True)
with col2:
    if st.button("🗑️ Clear Box", use_container_width=True):
        st.session_state["paste_box_v16"] = ""
        st.rerun()

pasted_data = st.text_area(
    "Tap & hold inside box -> Paste Formgrids race text (captures positional gains & Formline %):",
    key="paste_box_v16",
    height=200
)

if analyze_clicked:
    if not pasted_data.strip():
        st.error("Paste your copied Formgrids text first.")
    else:
        parsed_runners = parse_formgrids_text(pasted_data)
        if not parsed_runners:
            st.warning("Could not detect any runners. Make sure the copied text includes runner numbers, horse names, and weights.")
        else:
            results_df = score_runners(parsed_runners)
            st.success(f"Analyzed {len(results_df)} runners successfully!")

            top_picks = results_df.head(4)
            st.subheader("🏆 Top 4 Selections")
            pick_cols = st.columns(len(top_picks))
            for idx, (_, row) in enumerate(top_picks.iterrows()):
                with pick_cols[idx]:
                    st.metric(
                        label=f"#{idx + 1}: ({int(row['No'])}) {row['Horse']}",
                        value=f"{row['Score']} pts",
                        delta=row["Alert"] if row["Alert"] else f"Formline {row['Formline %']}%"
                    )

            st.subheader("📊 Full Race Ranking")
            st.dataframe(results_df, use_container_width=True)

