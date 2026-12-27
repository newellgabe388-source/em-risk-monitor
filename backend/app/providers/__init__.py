from . import bis, cbc, dgbas, ecb, fred, gdelt, gpr, imf, mof, sec, treasury, twse, world_bank

# Each provider module has NAME and fetch(countries, http) -> (DataFrame, list of error strings).
# One that serves a single country has ONLY = its code, and is skipped if that country is not covered.
SCORING = [world_bank, imf, bis, gpr, cbc, dgbas]
PROVIDERS = [*SCORING, ecb, mof, twse, sec, treasury]
LIVE = fred    # shown but never stored, see fred.py
NEWS = gdelt   # headlines are not observations, so they have their own shape and table
CONTEXT = {NEWS.NAME, *(p.NAME for p in PROVIDERS if p not in SCORING)}   # never part of a score
