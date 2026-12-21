from flask import Blueprint, abort, g, render_template

from outagebell.incidents import get_open_incident
from outagebell.sites import list_public_sites
from outagebell.statistics import get_availability, get_day_strip
from outagebell.views.storage import get_connection

blueprint = Blueprint("status", __name__)


@blueprint.get("/status")
def show_status() -> str:
    connection = get_connection()
    public_sites = list_public_sites(connection)
    if not public_sites:
        abort(404)
    overviews = [
        {
            "site": site,
            "incident": get_open_incident(connection, site["id"]),
            "availability": get_availability(connection, site["id"], g.now),
            "strip": get_day_strip(connection, site["id"], g.now),
        }
        for site in public_sites
    ]
    return render_template("status.html", overviews=overviews)


@blueprint.get("/healthz")
def show_health() -> tuple[str, int, dict[str, str]]:
    get_connection().execute("SELECT 1 FROM sites LIMIT 1")
    return "ok", 200, {"Content-Type": "text/plain"}
