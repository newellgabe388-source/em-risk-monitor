from . import bis, imf, world_bank

# Each provider module has NAME and fetch(countries, http) -> (DataFrame, list of error strings).
PROVIDERS = [world_bank, imf, bis]
