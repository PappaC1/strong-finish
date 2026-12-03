import re
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="SA Formgrids Multi-Race + Strong Finish (v9)", layout="wide"
)
st.title("🇿🇦 SA Multi-Race Formline & Strong Finish (v9)")


def parse_formgrids_v9(raw_text: str) -> pd.DataFrame:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    races = {}
    current_race = 1
    current_key = None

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
        "JOCKEY",
        "TRAINER",
        "EQUIP",
        "FIRST TIMER",
        "PREVIOUS RACES",
        "HORSE",
        "AGE",
        "SEX",
    }

    def is_valid_name(name: str) -> bool:
        name = re.sub(r"\s+", " ", name).strip().upper()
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
                "HOLLYWOODBETS",
                "MAIDEN",
                "HANDICAP",
                "PLATE",
                "STAKES",
                "TURF CLUB",
                "PRIZE",
            ]
        ):
            return False
        # Must contain at least 2 letters and not be a jockey/date line
        if not re.search(r"[A-Z]{2,}", name):
            return False
        return True

    # PASS 1: Detect Race Numbers & ALL Runners (including First-Timers in R1 & R2)
    for i, line in enumerate(lines):
        upper_line = line.upper()

        # Detect Race Header (e.g., "Race 1", "Race 2", "Card A Race 1")
        race_hdr = re.search(r"\bRACE\s*(\d{1,2})\b", upper_line)
        if race_hdr and len(line) < 60:
            current_race = int(race_hdr.group(1))
            continue

        # Pattern 1: Formgrids mobile row ("form1.60  7  LUCA DA WHEELS  28 Bet note" or "1  HORSE NAME  First timer")
        m1 = re.search(
            r"(?:form\d+\.\d+\s+|^\s*)(\d{1,2})\s+([A-Z][A-Z\s\'\-]{2,26}?)(?:\s+\d{1,3}\s+Bet note|\s+First timer|\s+\(\d+\)|\s+\d{2}\s*\(\d+\)|\s+[2-9]\s+[fcgmr]\b|\s+[A-Z][a-z]+|\s*$)",
            line,
        )
        if m1:
            h_no = int(m1.group(1))
            h_name = re.sub(r"\s+", " ", m1.group(2)).strip().upper()
            if 1 <= h_no <= 24 and is_valid_name(h_name):
                key = (current_race, h_no)
                if key not in races:
                    races[key] = {
                        "Race": current_race,
                        "No": h_no,
                        "Horse": h_name,
                        "Margins": [],
                        "Formline_Winners": 0,
                        "Formline_Placers": 0,
                        "Close_Finishes": 0,
                    }
                continue

        # Pattern 2: Split-line mobile paste where saddlecloth number is on one line ("1")
        # and the ALL-CAPS HORSE NAME is on the very next line ("SECRET ERUPTION")
        if re.match(r"^(\d{1,2})$", line) and i + 1 < len(lines):
            h_no = int(line)
            next_line = lines[i + 1].strip()
            if (
                1 <= h_no <= 24
                and next_line.isupper()
                and is_valid_name(next_line)
            ):
                h_name = re.sub(r"\s+", " ", next_line).strip()
                key = (current_race, h_no)
                if key not in races:
                    races[key] = {
                        "Race": current_race,
                        "No": h_no,
                        "Horse": h_name,
                        "Margins": [],
                        "Formline_Winners": 0,
                        "Formline_Placers": 0,
                        "Close_Finishes": 0,
                    }

    # PASS 2: Attach Margins, Formlines & Strong Finish Momentum
    current_race = 1
    for i, line in enumerate(lines):
        upper_line = line.upper()

        race_hdr = re.search(r"\bRACE\s*(\d{1,2})\b", upper_line)
        if race_hdr and len(line) < 60:
            current_race = int(race_hdr.group(1))
            continue

        for (r_no, h_no), data in races.items():
            if r_no == current_race:
                if re.search(
                    rf"(?:^|[·•\-\*]|\b{h_no})\s*{re.escape(data['Horse'])}\b",
                    upper_line,
                ):
                    current_key = (r_no, h_no)
                    break

        if re.match(r"^\d{4}-\d{2}-\d{2}\s+[A-Za-z\s]+\s+\d{3,4}", line):
            if i + 1 < len(lines):
                next_upper = re.sub(r"\s+", " ", lines[i + 1]).strip().upper()
                for (r_no, h_no), data in races.items():
                    if r_no == current_race and data["Horse"] == next_upper:
                        current_key = (r_no, h_no)
                        break

        # Extract LBH from Racecard/Result row
        race_lbh = re.search(
            r"\b(\d{1,2})\s+([A-Z][A-Z\s\'\-]{2,25}?)\s+(?:[A-Z][a-z]+.*?\s+)?(-?\d{1,2}\.\d{2})\s+\d{2,3}\.\d{2}",
            line,
        )
        if race_lbh:
            h_no = int(race_lbh.group(1))
            h_name = re.sub(r"\s+", " ", race_lbh.group(2)).strip().upper()
            lbh = float(race_lbh.group(3))
            key = (current_race, h_no)
            if key in races and races[key]["Horse"] == h_name:
                clean_m = 0.0 if lbh <= 0 else lbh
                races[key]["Margins"].append(clean_m)
                if clean_m <= 1.50:
                    races[key]["Close_Finishes"] += 1
                current_key = key
            continue

        # Extract Formline stats
        fl_row = re.match(
            r"^[·•\-\*]\s*([A-Z][A-Z\s\'\-]{2,25}?)\s+(\d+)\s+([A-Z][A-Z\s\'\-]{2,25}?)\s+(\d+)\s+(-?\d{1,2}\.\d{2})\b",
            upper_line,
        )
        if fl_row and current_key in races:
            wins = int(fl_row.group(2))
            fin_pos = int(fl_row.group(4))
            lbh = float(fl_row.group(5))
            clean_m = 0.0 if lbh <= 0 else lbh

            races[current_key]["Formline_Winners"] += wins
            if fin_pos in (2, 3):
                races[current_key]["Formline_Placers"] += 1
            if clean_m <= 1.50:
                races[current_key]["Close_Finishes"] += 1
            races[current_key]["Margins"].append(clean_m)

    return pd.DataFrame(list(races.values()))


def score_runners_v9(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    # First-timers with no margins get a neutral default of 4.0L
    df["Avg_LBH"] = df["Margins"].apply(
        lambda m: round(sum(m) / len(m), 2) if m else 4.0
    )

    def calc_strong_finish(row):
        margins = row["Margins"]
        improvement = 0.0
        if len(margins) >= 2:
            improvement = max(
                0.0, (sum(margins[1:]) / len(margins[1:])) - margins[0]
            )
        return round((row["Close_Finishes"] * 1.8) + (improvement * 1.5), 2)

    df["Strong_Finish_Pts"] = df.apply(calc_strong_finish, axis=1)

    df["Score"] = (
        10.0
        - (df["Avg_LBH"] * 1.15)
        + (df["Formline_Winners"] * 2.2)
        + (df["Formline_Placers"] * 1.3)
        + df["Strong_Finish_Pts"]
    ).round(2)

    return df.sort_values(by=["Race", "Score"], ascending=[True, False])


# --- Mobile UI ---
st.markdown(
    "**Ready v9:** Works for **Maiden / First-Timer races (R1–R2)** and"
    " **Handicaps (R3–R9)**. Paste 1 race or all races below."
)

if "paste_box_v9" not in st.session_state:
    st.session_state["paste_box_v9"] = ""

col1, col2 = st.columns([1, 1])
with col1:
    analyze_clicked = st.button(
        "🚀 Analyze Runners", type="primary", use_container_width=True
    )
with col2:
    if st.button("🗑️ Clear Box", use_container_width=True):
        st.session_state["paste_box_v9"] = ""
        st.rerun()

pasted_data = st.text_area(
    "Tap & hold inside box -> Paste:",
    key="paste_box_v9",
    height=200,
    placeholder="Paste Race 1 (or all races) from Formgrids here...",
)

if analyze_clicked:
    if pasted_data.strip():
        parsed_df = parse_formgrids_v9(pasted_data)
        if parsed_df.empty:
            st.warning(
                "No runners detected. Try scrolling down to the horse list on"
                " Formgrids before tapping 'Select All'."
            )
        else:
            scored_df = score_runners_v9(parsed_df)

            st.subheader("🎯 Top Selection Per Race")
            top_picks = scored_df.groupby("Race", as_index=False).first()
            st.dataframe(
                top_picks[[
                    "Race",
                    "No",
                    "Horse",
                    "Score",
                    "Strong_Finish_Pts",
                    "Avg_LBH",
                    "Formline_Winners",
                ]],
                use_container_width=True,
                hide_index=True,
            )

            st.subheader("📋 Full Field Rankings")
            for race_num, group in scored_df.groupby("Race"):
                with st.expander(
                    f"Race {race_num} ({len(group)} runners)", expanded=True
                ):
                    st.dataframe(
                        group[[
                            "No",
                            "Horse",
                            "Score",
                            "Strong_Finish_Pts",
                            "Avg_LBH",
                            "Formline_Winners",
                            "Formline_Placers",
                        ]],
                        use_container_width=True,
                        hide_index=True,
                    )
    else:
