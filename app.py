import re
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="SA Formgrids Multi-Race + Strong Finish (v10)", layout="wide"
)
st.title("🇿🇦 SA Multi-Race Formline & Strong Finish (v10)")


def clean_horse_name(raw_name: str) -> str:
    # Remove country suffixes like (AUS), (IRE) or asterisks (*)
    name = re.sub(r"\([A-Z]{2,4}\)", "", raw_name)
    name = name.replace("*", "")
    return re.sub(r"\s+", " ", name).strip().upper()


def parse_formgrids_v10(raw_text: str) -> pd.DataFrame:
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
        "SCRATCHED",
    }

    def is_valid_name(name: str) -> bool:
        name = clean_horse_name(name)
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
                "WORK RIDERS",
            ]
        ):
            return False
        if not re.search(r"[A-Z]{2,}", name):
            return False
        return True

    def detect_race_header(line: str):
        upper = line.upper().strip()
        # Matches "Race 4", "Race: 4", "R4", "Race 4 - 14:15"
        m = re.match(r"^(?:RACE|R)\s*:?\s*(\d{1,2})\b", upper)
        if m and len(line) < 65:
            r_num = int(m.group(1))
            if 1 <= r_num <= 12:
                return r_num
        m_mid = re.search(r"\bRACE\s+(\d{1,2})\b", upper)
        if m_mid and len(line) < 65:
            r_num = int(m_mid.group(1))
            if 1 <= r_num <= 12:
                return r_num
        return None

    # PASS 1: Detect Race Numbers & ALL Runners (including R4 & R7)
    for i, line in enumerate(lines):
        r_found = detect_race_header(line)
        if r_found is not None:
            current_race = r_found
            continue

        # Broad runner row matcher (handles form1.60, Bet note, First timer, (AUS), Work Riders, etc.)
        m1 = re.search(
            r"(?:form\d+\.\d+\s+|^\s*)(\d{1,2})\s+([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)(?:\s+\d{1,3}\s+Bet note|\s+First timer|\s+\(\d+\)|\s+\d{2}(?:\.\d)?\s*\(\d+\)|\s+[2-9]\s+[fcgmr]\b|\s+[A-Z][a-z]+|\s*$)",
            line,
        )
        if m1:
            h_no = int(m1.group(1))
            h_name = clean_horse_name(m1.group(2))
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

        # Split-line mobile paste ("4" on line 1, "HORSE NAME" on line 2)
        if re.match(r"^(\d{1,2})$", line) and i + 1 < len(lines):
            h_no = int(line)
            next_line = clean_horse_name(lines[i + 1])
            if (
                1 <= h_no <= 24
                and lines[i + 1].strip().isupper()
                and is_valid_name(next_line)
            ):
                key = (current_race, h_no)
                if key not in races:
                    races[key] = {
                        "Race": current_race,
                        "No": h_no,
                        "Horse": next_line,
                        "Margins": [],
                        "Formline_Winners": 0,
                        "Formline_Placers": 0,
                        "Close_Finishes": 0,
                    }

    # PASS 2: Attach Margins, Formlines & Strong Finish Momentum
    current_race = 1
    for i, line in enumerate(lines):
        r_found = detect_race_header(line)
        if r_found is not None:
            current_race = r_found
            continue

        upper_line = clean_horse_name(line)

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
                next_upper = clean_horse_name(lines[i + 1])
                for (r_no, h_no), data in races.items():
                    if r_no == current_race and data["Horse"] == next_upper:
                        current_key = (r_no, h_no)
                        break

        # Extract LBH from Racecard/Result row
        race_lbh = re.search(
            r"\b(\d{1,2})\s+([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)\s+(?:[A-Z][a-z]+.*?\s+)?(-?\d{1,2}\.\d{2})\s+\d{2,3}\.\d{2}",
            line,
        )
        if race_lbh:
            h_no = int(race_lbh.group(1))
            h_name = clean_horse_name(race_lbh.group(2))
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
            r"^[·•\-\*]\s*([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)\s+(\d+)\s+([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)\s+(\d+)\s+(-?\d{1,2}\.\d{2})\b",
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


def score_runners_v10(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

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
    "**Ready v10:** Paste Formgrids Racecards + Formlines below (supports all"
    " races including R4 & R7)."
)

if "paste_box_v10" not in st.session_state:
    st.session_state["paste_box_v10"] = ""

col1, col2 = st.columns([1, 1])
with col1:
    analyze_clicked = st.button(
        "🚀 Analyze Runners", type="primary", use_container_width=True
    )
with col2:
    if st.button("🗑️ Clear Box", use_container_width=True):
        st.session_state["paste_box_v10"] = ""
        st.rerun()

pasted_data = st.text_area(
    "Tap & hold inside box -> Paste:",
    key="paste_box_v10",
    height=200,
    placeholder="Paste Formgrids text here...",
)

if analyze_clicked:
    if not pasted_data.strip():
        st.error("Paste your copied Formgrids text first.")
    else:
        parsed_df = parse_formgrids_v10(pasted_data)
        if parsed_df.empty:
            st.warning(
                "No runners detected. Make sure you copied the Racecard horse"
                " list."
            )
        else:
            scored_df = score_runners_v10(parsed_df)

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

            # Check if any race between 1 and max race was missed
            found_races = set(scored_df["Race"].unique())
            max_race = max(found_races)
            missing = [r for r in range(1, max_race + 1) if r not in found_races]
            if missing:
                st.info(
                    f"Note: Races {missing} were not found in the pasted text."
                    " Paste them individually if you didn't copy those tabs yet."
