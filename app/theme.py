"""Design tokens — dark theme first (v1).

All colors, radii, spacing, and text styles live here. Views must never
contain hardcoded hex colors, sizes, or dimensions: import from this module.
Legibility beats beauty — used with gloves on, on a moving vehicle, in
sunlight, so contrast is deliberately high and touch targets are >= 48dp.
"""

# ---------------------------------------------------------------- colors ---
BG = "#0F1115"  # app background
SURFACE = "#1A1D24"  # cards, sheets
SURFACE_ALT = "#232733"  # raised cards, inputs
ON_SURFACE = "#ECEFF1"  # primary text on surfaces
TEXT_SECONDARY = "#9AA0A6"  # secondary text, hints
DIVIDER = "#2E3340"

ACCENT = "#FF6B35"  # primary action color (ride orange)
ON_ACCENT = "#FFFFFF"
ACCENT_CURRENT_USER = "#4FC3F7"  # the current user's distinct ring/accent

DANGER = "#FF5252"  # SOS, destructive
SUCCESS = "#66BB6A"  # reached stop, connected
OFFLINE = "#78909C"  # greyed-out offline riders, offline banner
WARNING = "#FFD54F"

# Fixed, distinguishable marker palette — one per member, assigned in join
# order. Ten entries to match max_members = 10.
MEMBER_COLORS = (
    "#FF6B35",
    "#4FC3F7",
    "#81C784",
    "#FFD54F",
    "#BA68C8",
    "#4DD0E1",
    "#F06292",
    "#A1887F",
    "#9FA8DA",
    "#FF8A65",
)

# ----------------------------------------------------------------- radii ---
RADIUS_S = 8.0
RADIUS_M = 12.0
RADIUS_L = 16.0
RADIUS_PILL = 999.0

# Aliases used by views (keep single source of truth above).
RADIUS_INPUT = RADIUS_M
RADIUS_BUTTON = RADIUS_M
RADIUS_CARD = RADIUS_M

# --------------------------------------------------------------- spacing ---
SPACING_XS = 4
SPACING_S = 8
SPACING_M = 12
SPACING_L = 16
SPACING_XL = 24
SPACING_XXL = 32

# Aliases used by views.
SPACING_SM = SPACING_S
SPACING_MD = SPACING_M
SPACING_LG = SPACING_L

# ---------------------------------------------------------- derived text ---
ON_SURFACE_MUTED = TEXT_SECONDARY
SURFACE_BORDER = DIVIDER
ERROR = DANGER

# ------------------------------------------------------------ touch size ---
MIN_TOUCH_TARGET = 48.0  # dp — minimum interactive control size

# ------------------------------------------------------------ text sizes ---
FONT_SIZE_DISPLAY = 32.0
FONT_SIZE_HEADLINE = 24.0
FONT_SIZE_TITLE = 18.0
FONT_SIZE_BODY = 16.0
FONT_SIZE_LABEL = 14.0
FONT_SIZE_CAPTION = 12.0
