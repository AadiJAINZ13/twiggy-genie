from fastapi import HTTPException


def menu_params(data,profile):
    params = data.copy()
    params["exclude"] = sorted(set(profile.allergens).union(data["exclude"]))
    requested = data["diet"]
    if profile.diet in ("veg","jain"):
        if requested in ("nonveg","egg"):
            raise HTTPException(422)
        params["diet"] = "jain" if "jain" in (requested,profile.diet) else "veg"
    elif profile.diet=="egg":
        if requested=="nonveg":
            raise HTTPException(422)
        if requested=="any":
            params["diet"]="egg"
    if profile.budget is not None:
        params["max_total"] = min(data.get("max_total",profile.budget),profile.budget)
    return params
