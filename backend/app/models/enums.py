"""Tập giá trị chuẩn (Bảng 4.2)."""
from enum import Enum


class StrEnum(str, Enum):
    def __str__(self) -> str:  # pragma: no cover
        return self.value


class Allergen(StrEnum):
    seafood = "seafood"
    shellfish = "shellfish"
    fish = "fish"
    peanut = "peanut"
    tree_nut = "tree_nut"
    egg = "egg"
    milk = "milk"
    soy = "soy"
    gluten = "gluten"


# "Hải sản" là nhóm bao trùm: dị ứng hải sản thì loại cả cá lẫn giáp xác/nhuyễn thể,
# kể cả khi món chỉ được gắn nhãn "fish" hoặc "shellfish".
ALLERGEN_IMPLIES: dict[Allergen, set[Allergen]] = {
    Allergen.seafood: {Allergen.fish, Allergen.shellfish},
}


def expand_allergens(allergens) -> set[Allergen]:
    """Mở rộng danh sách dị ứng của người dùng theo ALLERGEN_IMPLIES."""
    out = {Allergen(a) for a in allergens}
    for a in list(out):
        out |= ALLERGEN_IMPLIES.get(a, set())
    return out


class FoodTag(StrEnum):
    pork = "pork"
    beef = "beef"
    chicken = "chicken"
    duck = "duck"
    organ = "organ"
    vegetarian = "vegetarian"
    fried = "fried"
    low_fat = "low_fat"
    spicy = "spicy"
    noodle = "noodle"
    rice = "rice"
    soup = "soup"


class MealType(StrEnum):
    breakfast = "breakfast"
    lunch = "lunch"
    dinner = "dinner"
    snack = "snack"


class Goal(StrEnum):
    lose_fat = "lose_fat"
    maintain = "maintain"
    gain_muscle = "gain_muscle"


class Sex(StrEnum):
    male = "male"
    female = "female"


class Equipment(StrEnum):
    bodyweight = "bodyweight"
    dumbbell = "dumbbell"
    barbell = "barbell"
    machine = "machine"
    cable = "cable"
    band = "band"
    kettlebell = "kettlebell"


class Level(StrEnum):
    beginner = "beginner"
    intermediate = "intermediate"
    advanced = "advanced"


LEVEL_RANK = {Level.beginner: 0, Level.intermediate: 1, Level.advanced: 2}


class ProfileStatus(StrEnum):
    ok = "ok"
    incomplete = "incomplete"
    refused = "refused"


class PlanStatus(StrEnum):
    valid = "valid"
    scaled = "scaled"
    invalid = "invalid"


class PlanMode(StrEnum):
    full = "full"
    llm_only = "llm_only"
    db_no_validator = "db_no_validator"


class MessageRole(StrEnum):
    user = "user"
    assistant = "assistant"
    tool = "tool"


class ToolName(StrEnum):
    get_plan_overview = "get_plan_overview"
    update_profile = "update_profile"
    regenerate_meal_plan = "regenerate_meal_plan"
    swap_meal = "swap_meal"
    regenerate_workout_plan = "regenerate_workout_plan"
    replace_exercise = "replace_exercise"





SERVING_STEPS = (0.5, 1.0, 1.5, 2.0)

MEAL_LABELS_VI = {
    MealType.breakfast: "Bữa sáng",
    MealType.lunch: "Bữa trưa",
    MealType.dinner: "Bữa tối",
    MealType.snack: "Bữa phụ",
}
