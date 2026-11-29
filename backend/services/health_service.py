"""AQI category labels and concise outdoor activity guidance."""

BANDS = (
    (50, "Good", "green", "Enjoy outdoor activities as usual.", "Enjoy outdoor activities as usual; people with asthma may follow their usual care plan."),
    (100, "Moderate", "yellow", "Air is acceptable for most people.", "If you are unusually sensitive, including with asthma, consider reducing prolonged or heavy outdoor exertion."),
    (150, "Unhealthy for Sensitive Groups", "orange", "Most people can continue normal activity; consider reducing prolonged or heavy exertion if symptoms occur.", "People with asthma, children, and older adults should reduce prolonged or heavy outdoor exertion and choose cleaner indoor activity if symptoms occur."),
    (200, "Unhealthy", "red", "Reduce prolonged or heavy outdoor exertion.", "People with asthma, children, and older adults should avoid prolonged or heavy outdoor exertion and move activity indoors."),
    (300, "Very Unhealthy", "purple", "Avoid prolonged or heavy outdoor activity.", "People with asthma, children, and older adults should avoid outdoor physical activity and stay in cleaner indoor air."),
    (500, "Hazardous", "maroon", "Avoid outdoor physical activity and stay in cleaner indoor air.", "People with asthma, children, and older adults should remain indoors in cleaner air and follow their care plans."),
)


def classify_aqi(aqi: float) -> dict:
    value = max(0.0, min(500.0, float(aqi)))
    for ceiling, category, color, general, sensitive in BANDS:
        if value <= ceiling:
            return {"category": category, "color_name": color,
                    "guidance": {"general_public": general, "sensitive_groups": sensitive}}
    return {"category": "Hazardous", "color_name": "maroon", "guidance": {"general_public": BANDS[-1][3], "sensitive_groups": BANDS[-1][4]}}
