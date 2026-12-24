"""Checks and cleans the user's profile before it is saved."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

# Middle point of each city's restaurants. Used as the user's location for delivery time.
CITIES = {
    "Bengaluru": (12.9680, 77.5871),
    "Mumbai": (19.0590, 72.8782),
    "Delhi": (28.6225, 77.2146),
    "Hyderabad": (17.3892, 78.4804),
    "Pune": (18.5116, 73.8745),
    "Chennai": (13.0689, 80.2747),
}

# Genie can answer in these languages everywhere, plus the local language of each city.
COMMON_LANGUAGES = ["English", "Hindi", "Hinglish"]
LOCAL_LANGUAGE = {
    "Bengaluru": "Kannada",
    "Mumbai": "Marathi",
    "Delhi": "Punjabi",
    "Hyderabad": "Telugu",
    "Pune": "Marathi",
    "Chennai": "Tamil",
}


def languages_in(city):
    return [*COMMON_LANGUAGES, LOCAL_LANGUAGE[city]]


# The only allergens the dataset labels. We cannot check any others.
KNOWN_ALLERGENS = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}

# Different words people use -> the labels in our dataset.
ALLERGEN_WORDS = {
    "peanuts": ["peanut"],
    "tree_nuts": ["tree_nut"],
    "nut": ["peanut", "tree_nut"],  # unclear, so block both to be safe
    "nuts": ["peanut", "tree_nut"],
    "milk": ["dairy"],
    "lactose": ["dairy"],
    "wheat": ["gluten"],
    "eggs": ["egg"],
    "soya": ["soy"],
    "prawn": ["shellfish"],
    "prawns": ["shellfish"],
    "shrimp": ["shellfish"],
    "crab": ["shellfish"],
}


def clean_allergens(words):
    """["Peanuts", "tree nut"] -> ["peanut", "tree_nut"]"""
    result = set()
    for word in words:
        word = word.strip().lower().replace(" ", "_").replace("-", "_")
        if word:
            result.update(ALLERGEN_WORDS.get(word, [word]))
    return sorted(result)


class Profile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default=[], max_length=20)
    city: str
    address: str | None = Field(default=None, max_length=300)
    budget: int | None = Field(default=None, gt=0)
    language: str = "English"

    @field_validator("allergens")
    @classmethod
    def check_allergens(cls, value):
        return clean_allergens(value)

    @field_validator("city")
    @classmethod
    def check_city(cls, value):
        name = value.strip().title()
        name = {"Bangalore": "Bengaluru", "New Delhi": "Delhi", "Bombay": "Mumbai"}.get(name, name)
        if name not in CITIES:
            raise ValueError("City must be one of: " + ", ".join(CITIES))
        return name

    @model_validator(mode="after")
    def check_language(self):
        """A Telugu speaker who moves the city to Pune goes back to English."""
        if self.language not in languages_in(self.city):
            self.language = "English"
        return self

    def as_columns(self):
        """The values to save in the users table."""
        lat, lng = CITIES[self.city]
        return {
            "diet": self.diet,
            "allergens": self.allergens,
            "city": self.city,
            "address": self.address or f"City centre, {self.city}",
            "lat": lat,
            "lng": lng,
            "budget": self.budget,
            "language": self.language,
        }
