import math
import io
import requests
import streamlit as st
import matplotlib.pyplot as plt


def calculate_fresnel_radius(frequency_ghz, total_distance_km, obstacle_distance_km):
    d1 = obstacle_distance_km
    d2 = total_distance_km - obstacle_distance_km

    if d1 <= 0 or d2 <= 0:
        raise ValueError("Obstacle must be inside the link.")

    return 17.32 * math.sqrt((d1 * d2) / (frequency_ghz * total_distance_km))


def interpolate(value_a, value_b, total_distance, point_distance):
    ratio = point_distance / total_distance
    return value_a + ratio * (value_b - value_a)


def haversine_distance_km(lat1, lon1, lat2, lon2):
    earth_radius_km = 6371.0

    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    delta_lat = math.radians(lat2 - lat1)
    delta_lon = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1_rad)
        * math.cos(lat2_rad)
        * math.sin(delta_lon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return earth_radius_km * c


def fetch_profile_from_opentopodata(lat_a, lon_a, lat_b, lon_b, samples):
    locations = []

    for i in range(samples):
        ratio = i / (samples - 1)
        lat = lat_a + ratio * (lat_b - lat_a)
        lon = lon_a + ratio * (lon_b - lon_a)
        locations.append(f"{lat},{lon}")

    url = "https://api.opentopodata.org/v1/aster30m"
    params = {"locations": "|".join(locations)}

    response = requests.get(url, params=params, timeout=20)
    response.raise_for_status()

    data = response.json()

    if "results" not in data:
        raise RuntimeError("OpenTopoData did not return results.")

    total_distance = haversine_distance_km(lat_a, lon_a, lat_b, lon_b)

    profile = []

    for i, item in enumerate(data["results"]):
        elevation = item.get("elevation")

        if elevation is None:
            raise RuntimeError("Elevation was not found for one of the points.")

        distance = total_distance * i / (samples - 1)
        profile.append((distance, float(elevation)))

    return total_distance, profile


def interpolate_profile(profile, point_distance):
    if point_distance <= profile[0][0]:
        return profile[0][1]

    if point_distance >= profile[-1][0]:
        return profile[-1][1]

    for i in range(len(profile) - 1):
        d_left, h_left = profile[i]
        d_right, h_right = profile[i + 1]

        if d_left <= point_distance <= d_right:
            return interpolate(h_left, h_right, d_right - d_left, point_distance - d_left)

    return profile[-1][1]


def get_clearance_status(relative_clearance):
    if relative_clearance >= 0.6:
        return "CLEAR"
    elif relative_clearance >= 0:
        return "WARNING"
    else:
        return "BLOCKED"


def build_report(
    mode,
    frequency,
    total_distance,
    obstacle_distance,
    f1,
    required_clearance,
    ground_a,
    ground_b,
    local_ground,
    antenna_a,
    antenna_b,
    antenna_top_a,
    antenna_top_b,
    obstacle_height,
    obstacle_top,
    beam_height,
    clearance,
    relative_clearance,
    status,
    profile_source,
    profile_points,
):
    return f"""FRESNEL ZONE REPORT
=============================================

Mode:                       {mode}
Frequency:                  {frequency:.3f} GHz
Total link distance:        {total_distance:.3f} km
Obstacle position:          {obstacle_distance:.3f} km
Distance d1:                {obstacle_distance:.3f} km
Distance d2:                {total_distance - obstacle_distance:.3f} km

First Fresnel radius:       {f1:.2f} m
Required 0.6F1 clearance:   {required_clearance:.2f} m

Ground A elevation:         {ground_a:.2f} m
Ground B elevation:         {ground_b:.2f} m
Local ground at obstacle:   {local_ground:.2f} m

Antenna A above ground:     {antenna_a:.2f} m
Antenna B above ground:     {antenna_b:.2f} m
Antenna A top elevation:    {antenna_top_a:.2f} m
Antenna B top elevation:    {antenna_top_b:.2f} m

Obstacle above ground:      {obstacle_height:.2f} m
Obstacle top elevation:     {obstacle_top:.2f} m

Beam height at obstacle:    {beam_height:.2f} m
Actual clearance:           {clearance:.2f} m
Relative clearance hc/F1:   {relative_clearance:.2f}
Clearance status:           {status}

Status rules:
CLEAR:                      clearance >= 0.6F1
WARNING:                    0 <= clearance < 0.6F1
BLOCKED:                    clearance < 0

Terrain profile source:     {profile_source}
Terrain profile points:     {profile_points}
"""


def build_plot(
    profile,
    total_distance,
    obstacle_distance,
    antenna_top_a,
    antenna_top_b,
    obstacle_top,
    local_ground,
    f1_radius,
    required_clearance,
    beam_height,
    clearance,
    status,
):
    distances = [point[0] for point in profile]
    elevations = [point[1] for point in profile]

    required_level = obstacle_top + required_clearance
    status_color = "green" if status == "CLEAR" else "orange" if status == "WARNING" else "red"

    fig, ax = plt.subplots(figsize=(12, 6))

    ax.plot(distances, elevations, linewidth=2.5)
    ax.plot([0, total_distance], [antenna_top_a, antenna_top_b], linewidth=2)

    ax.vlines(
        obstacle_distance,
        local_ground,
        obstacle_top,
        linewidth=4,
        color="red",
    )

    ax.hlines(
        required_level,
        max(0, obstacle_distance - total_distance * 0.08),
        min(total_distance, obstacle_distance + total_distance * 0.08),
        linestyles="dashed",
        linewidth=2,
        color="blue",
    )

    ax.vlines(
        obstacle_distance + total_distance * 0.02,
        obstacle_top,
        beam_height,
        linestyles="dotted",
        linewidth=2,
        color=status_color,
    )

    ax.scatter([0, total_distance], [antenna_top_a, antenna_top_b], s=45, color="black")

    ax.text(0, antenna_top_a, " A / Tx", fontsize=10, va="bottom")
    ax.text(total_distance, antenna_top_b, " B / Rx", fontsize=10, va="bottom", ha="right")

    ax.text(
        obstacle_distance,
        obstacle_top,
        "obstacle",
        fontsize=9,
        color="red",
        ha="center",
        va="bottom",
    )

    ax.text(
        obstacle_distance + total_distance * 0.03,
        (obstacle_top + beam_height) / 2,
        f"clearance = {clearance:.2f} m",
        fontsize=10,
        color=status_color,
        va="center",
    )

    ax.text(
        obstacle_distance - total_distance * 0.03,
        required_level,
        "safe level",
        fontsize=9,
        color="blue",
        ha="right",
        va="bottom",
    )

    ax.text(
        total_distance * 0.55,
        max(antenna_top_a, antenna_top_b),
        "radio beam",
        fontsize=10,
        va="bottom",
    )

    ax.text(
        total_distance * 0.5,
        min(elevations),
        "terrain profile",
        fontsize=10,
        color="saddlebrown",
        ha="center",
        va="top",
    )

    ax.set_title("Fresnel Zone and Terrain Profile")
    ax.set_xlabel("Distance along the link, km")
    ax.set_ylabel("Absolute elevation, m")
    ax.grid(True, alpha=0.25)

    summary_text = (
        f"Status: {status}\n"
        f"F1: {f1_radius:.2f} m\n"
        f"Required 0.6F1: {required_clearance:.2f} m\n"
        f"Beam: {beam_height:.2f} m\n"
        f"Obstacle: {obstacle_top:.2f} m\n"
        f"Clearance: {clearance:.2f} m"
    )

    ax.text(
        1.02,
        0.98,
        summary_text,
        transform=ax.transAxes,
        fontsize=9,
        va="top",
        bbox=dict(boxstyle="round", facecolor="white", edgecolor="lightgray"),
    )

    fig.tight_layout()
    return fig


st.set_page_config(page_title="Fresnel Zone Calculator", layout="wide")

st.title("Fresnel Zone Calculator")
st.caption("Расчёт первой зоны Френеля, клиренса и профиля радиорелейного пролёта")

mode = st.radio(
    "Режим расчёта",
    ["Manual terrain", "OpenTopoData terrain"],
    horizontal=True,
)

col_left, col_right = st.columns([1, 2])

with col_left:
    st.subheader("Input parameters")

    frequency = st.number_input("Частота, ГГц", min_value=0.001, value=18.0, step=1.0)
    obstacle_distance = st.number_input("Расстояние до препятствия, км", min_value=0.001, value=10.0, step=0.5)

    antenna_a = st.number_input("Антенна A над землёй, м", value=30.0, step=1.0)
    antenna_b = st.number_input("Антенна B над землёй, м", value=30.0, step=1.0)
    obstacle_height = st.number_input("Препятствие над землёй, м", value=25.0, step=1.0)

    if mode == "Manual terrain":
        total_distance = st.number_input("Длина линка, км", min_value=0.001, value=10.0, step=0.5)
        ground_a = st.number_input("Рельеф A, м", value=100.0, step=1.0)
        ground_b = st.number_input("Рельеф B, м", value=100.0, step=1.0)

        profile = [(0.0, ground_a), (total_distance, ground_b)]
        profile_source = "Manual A/B interpolation"

    else:
        lat_a = st.number_input("Latitude A", value=55.7522, format="%.6f")
        lon_a = st.number_input("Longitude A", value=37.6156, format="%.6f")
        lat_b = st.number_input("Latitude B", value=55.8200, format="%.6f")
        lon_b = st.number_input("Longitude B", value=37.9000, format="%.6f")
        samples = st.number_input("Точек профиля", min_value=2, max_value=100, value=30, step=1)

        if "profile" not in st.session_state:
            st.session_state.profile = None
            st.session_state.total_distance = None

        if st.button("Load terrain profile"):
            try:
                total_distance_loaded, profile_loaded = fetch_profile_from_opentopodata(
                    lat_a,
                    lon_a,
                    lat_b,
                    lon_b,
                    int(samples),
                )

                st.session_state.profile = profile_loaded
                st.session_state.total_distance = total_distance_loaded

                st.success(
                    f"Профиль загружен: {len(profile_loaded)} точек. "
                    f"Длина линка: {total_distance_loaded:.3f} км."
                )

            except Exception as error:
                st.error(f"Ошибка загрузки профиля: {error}")

        if st.session_state.profile is None:
            st.warning("Сначала нажмите Load terrain profile.")
            st.stop()

        profile = st.session_state.profile
        total_distance = st.session_state.total_distance
        ground_a = profile[0][1]
        ground_b = profile[-1][1]
        profile_source = "OpenTopoData / ASTER30M"

    calculate_button = st.button("Calculate")


if calculate_button:
    if obstacle_distance <= 0 or obstacle_distance >= total_distance:
        st.error("Расстояние до препятствия должно быть больше 0 и меньше длины линка.")
        st.stop()

    f1 = calculate_fresnel_radius(frequency, total_distance, obstacle_distance)
    required_clearance = 0.6 * f1

    local_ground = interpolate_profile(profile, obstacle_distance)

    antenna_top_a = ground_a + antenna_a
    antenna_top_b = ground_b + antenna_b

    beam_height = interpolate(
        antenna_top_a,
        antenna_top_b,
        total_distance,
        obstacle_distance,
    )

    obstacle_top = local_ground + obstacle_height

    clearance = beam_height - obstacle_top
    relative_clearance = clearance / f1

    status = get_clearance_status(relative_clearance)

    report_text = build_report(
        mode,
        frequency,
        total_distance,
        obstacle_distance,
        f1,
        required_clearance,
        ground_a,
        ground_b,
        local_ground,
        antenna_a,
        antenna_b,
        antenna_top_a,
        antenna_top_b,
        obstacle_height,
        obstacle_top,
        beam_height,
        clearance,
        relative_clearance,
        status,
        profile_source,
        len(profile),
    )

    with col_right:
        st.subheader("Result")

        if status == "CLEAR":
            st.success("CLEAR")
        elif status == "WARNING":
            st.warning("WARNING")
        else:
            st.error("BLOCKED")

        st.text(report_text)

        fig = build_plot(
            profile,
            total_distance,
            obstacle_distance,
            antenna_top_a,
            antenna_top_b,
            obstacle_top,
            local_ground,
            f1,
            required_clearance,
            beam_height,
            clearance,
            status,
        )

        st.pyplot(fig)

        csv_text = "distance_km,elevation_m\n"
        for distance, elevation in profile:
            csv_text += f"{distance:.6f},{elevation:.2f}\n"

        png_buffer = io.BytesIO()
        fig.savefig(png_buffer, format="png", dpi=300, bbox_inches="tight")
        png_buffer.seek(0)

        st.download_button(
            "Download report TXT",
            report_text,
            file_name="fresnel_report.txt",
            mime="text/plain",
        )

        st.download_button(
            "Download terrain profile CSV",
            csv_text,
            file_name="terrain_profile.csv",
            mime="text/csv",
        )

        st.download_button(
            "Download diagram PNG",
            png_buffer,
            file_name="fresnel_diagram.png",
            mime="image/png",
        )

else:
    with col_right:
        st.info("Введите параметры и нажмите Calculate.")