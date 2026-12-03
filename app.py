import re
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="SA Formgrids + Strong Finish Analyzer", layout="wide"
)
st.title("🇿🇦 SA Formline + Strong Finish Analyzer (v7)")


def parse_formgrids_v7(raw_text: str) -> pd.DataFrame:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    todays_runners = {}
    current_runner = None

    blocked_terms = {
        "COMING OUT TO WIN",
        "COMING OUT TO WIN/2ND",
        "WINS",
        "2ND'S",
        "FORM SOURCE",
        "FIN LBH",
        "DR WGHT",
        "MONTHS",
        "DAYS",
        "WEEKS",
        "GOING BACK",
        "RACECARD",
        "FORMLINES",
        "RESULTS",
        "ENTRIES",
        "BET NOTE",
    }

    # Closing speed & trouble-in-running keywords from SA form comments
    strong_finish_keywords = [
        "ran on",
        "running on",
        "strong finish",
        "flew",
        "flying",
        "fastest",
        "finishing well",
        "late effort",
        "late charge",
        "unlucky",
        "no room",
        "hemmed in",
        "baulked",
        "switched",
        "stayed on",
    ]

    def is_valid_name(name: str) -> bool:
        name = name.strip().upper()
        if len(name) < 3 or name in blocked_terms:
            return False
        if any(
            term in name
            for term in [
                "COMING OUT",
                "MONTHS",
                "FORMGRIDS",
                "COPYRIGHT",
                "WATCHLIST",
            ]
        ):
            return False
        return True

    # PASS 1: Detect Today's Racecard Runners
    for line in lines:
        fg_rc = re.search(
            r"(?:form\d+\.\d+\s+|^\s*)(\d{1,2})\s+([A-Z][A-Z\s\'\-]{2,25}?)\s+(?:\d{1,3}\s+Bet note|\(\d+\)|\d{2}\s*\(\d+\))",
            line,
        )
        if fg_rc:
            h_no = int(fg_rc.group(1))
            h_name = re.sub(r"\s+", " ", fg_rc.group(2)).strip().upper()
            if is_valid_name(h_name) and h_name not in todays_runners:
                todays_runners[h_name] = {
                    "No": h_no,
                    "Horse": h_name,
                    "Margins": [],
                    "Formline_Winners": 0,
                    "Formline_Placers": 0,
                    "Strong_Finish": 0,
                }
            continue

        plain_rc = re.match(
            r"^(\d{1,2})\s+([A-Z][A-Z\s\'\-]{2,25}?)(?:\s+\d|\s*$)",
            line,
        )
        if plain_rc:
            h_no = int(plain_rc.group(1))
            h_name = re.sub(r"\s+", " ", plain_rc.group(2)).strip().upper()
            if is_valid_name(h_name) and h_name not in todays_runners:
                todays_runners[h_name] = {
                    "No": h_no,
                    "Horse": h_name,
                    "Margins": [],
                    "Formline_Winners": 0,
                    "Formline_Placers": 0,
                    "Strong_Finish": 0,
                }

    # PASS 2: Attach Lengths Behind, Formlines & Strong Finish cues strictly to Today's Runners
    for i, line in enumerate(lines):
        upper_line = line.upper()
        lower_line = line.lower()

        for r_name in todays_runners:
            if re.search(
                rf"(?:^|[·•\-\*]|\b\d{{1,2}})\s*{re.escape(r_name)}\b",
                upper_line,
            ):
                current_runner = r_name
                break

        if re.match(r"^\d{4}-\d{2}-\d{2}\s+[A-Za-z\s]+\s+\d{3,4}", line):
            if i + 1 < len(lines):
                next_upper = re.sub(r"\s+", " ", lines[i + 1]).strip().upper()
                if next_upper in todays_runners:
                    current_runner = next_upper

        # Check for Strong Finish comments on the active runner
        if current_runner in todays_runners:
            if any(kw in lower_line for kw in strong_finish_keywords):
                todays_runners[current_runner]["Strong_Finish"] += 1

        # Extract LBH from Racecard/Result row
        race_lbh = re.search(
            r"\b(\d{1,2})\s+([A-Z][A-Z\s\'\-]{2,25}?)\s+(?:[A-Z][a-z]+.*?\s+)?(-?\d{1,2}\.\d{2})\s+\d{2,3}\.\d{2}",
            line,
        )
        if race_lbh:
            h_name = re.sub(r"\s+", " ", race_lbh.group(2)).strip().upper()
            lbh = float(race_lbh.group(3))
            if h_name in todays_runners:
                todays_runners[h_name]["Margins"].append(
                    0.0 if lbh <= 0 else lbh
                )
                current_runner = h_name
            continue

        # Extract Formline stats
        fl_row = re.match(
            r"^[·•\-\*]\s*([A-Z][A-Z\s\'\-]{2,25}?)\s+(\d+)\s+([A-Z][A-Z\s\'\-]{2,25}?)\s+(\d+)\s+(-?\d{1,2}\.\d{2})\b",
            upper_line,
        )
        if fl_row and current_runner in todays_runners:
            wins = int(fl_row.group(2))
            fin_pos = int(fl_row.group(4))
            lbh = float(fl_row.group(5))

            todays_runners[current_runner]["Formline_Winners"] += wins
            if fin_pos in (2, 3):
                todays_runners[current_runner]["Formline_Placers"] += 1
            todays_runners[current_runner]["Margins"].append(
                0.0 if lbh <= 0 else lbh
            )

    return pd.DataFrame(list(todays_runners.values()))


def score_runners_v7(df: pd.DataFrame, manual_sf_horses: list) -> pd.DataFrame:
    if df.empty:
        return df

    df["Avg_LBH"] = df["Margins"].apply(
        lambda m: round(sum(m) / len(m), 2) if m else 3.0
    )

    # Combine auto-detected Strong Finish keywords + any manual Strong Finish tags
    df["SF_Total"] = df.apply(
        lambda r: r["Strong_Finish"]
        + (1 if r["Horse"] in manual_sf_horses else 0),
        axis=1,
    )

    # Base v6 score + Strong Finish multiplier (+2.5 per strong finish signal)
    df["Score"] = (
        10.0
        - (df["Avg_LBH"] * 1.4)
        + (df["Formline_Winners"] * 2.5)
        + (df["Formline_Placers"] * 1.1)
        + (df["SF_Total"] * 2.5)
    ).round(2)

    return df.sort_values(by="Score", ascending=False)


# --- Mobile UI ---
st.markdown(
    "**Ready v7 (Strong Finish):** Paste today's **Racecard** + **Formlines**"
    " below to compare against v6."
)

if "paste_box_v7" not in st.session_state:
    st.session_state["paste_box_v7"] = ""

col1, col2 = st.columns([1, 1])
with col1:
    analyze_clicked = st.button(
        "🚀 Analyze Runners", type="primary", use_container_width=True
    )
with col2:
    if st.button("🗑️ Clear Box", use_container_width=True):
        st.session_state["paste_box_v7"] = ""
        st.rerun()

pasted_data = st.text_area(
    "Tap & hold inside box -> Paste:",
    key="paste_box_v7",
    height=200,
    placeholder="1. Paste Racecard\n2. Paste Formlines underneath...",
)

if pasted_data.strip():
    parsed_df = parse_formgrids_v7(pasted_data)
    if not parsed_df.empty:
        # Optional mobile multi-select to manually tag Strong Finish runners from race replays/400m splits
        manual_sf = st.multiselect(
            "⚡ Bonus: Tag any runner with Strong 400m-Finish / Replay Eye-Catcher:",
            options=parsed_df["Horse"].tolist(),
        )
        scored_df = score_runners_v7(parsed_df, manual_sf)
        st.subheader("🏆 Ranked Runners (v7 + Strong Finish)")
        st.dataframe(
            scored_df[[
                "No",
                "Horse",
                "Score",
                "Avg_LBH",
                "Formline_Winners",
                "Formline_Placers",
                "SF_Total",
            ]],
            use_container_width=True,
            hide_index=True,
        )
    elif analyze_clicked:
        st.warning(
            "No numbered racecard runners detected. Make sure you paste the"
            " Racecard first!"
        )
elif analyze_clicked:
    st.error("Paste your copied Formgrids text first.")
