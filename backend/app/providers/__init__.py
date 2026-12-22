from . import bis, fred, gdelt, gpr, imf, world_bank

# Each provider module has NAME and fetch(countries, http) -> (DataFrame, list of error strings).
PROVIDERS = [world_bank, imf, bis, gpr]
LIVE = fred    # shown but never stored, see fred.py
NEWS = gdelt   # headlines are not observations, so they have their own shape and table
