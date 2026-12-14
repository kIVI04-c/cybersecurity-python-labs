"""Налаштування варіанта ЛР №5."""

from dataclasses import dataclass


@dataclass(frozen=True)
class VariantSettings:
    """Предметна сфера, зміст показників і поріг T для y."""

    domain: str
    unit: str
    x_label: str
    y_label: str
    threshold: float


# Реалізовано лише власний варіант (VARIANT_NUMBER = 8).
VARIANTS: dict[int, VariantSettings] = {
    8: VariantSettings(
        domain="Спортивні тренування",
        unit="тренування",
        x_label="Тривалість, хв",
        y_label="Витрати енергії, ккал",
        threshold=500,
    ),
}
