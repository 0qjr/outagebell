import sqlite3

from flask import Blueprint, abort, g, redirect, render_template, request, url_for
from werkzeug.wrappers import Response

from outagebell import sites
from outagebell.chart import build_chart
from outagebell.incidents import get_open_incident, list_incidents
from outagebell.security import is_logged_in
from outagebell.statistics import (
    PERIODS,
    get_availability,
    get_day_strip,
    get_incidents_between,
    get_latest_check,
    get_response_points,
)
from outagebell.views.storage import get_config, get_connection

blueprint = Blueprint("dashboard", __name__)


@blueprint.before_request
def require_login() -> Response | None:
    if not is_logged_in(get_config().password_hash):
        return redirect(url_for("auth.show_login"))
    return None


@blueprint.get("/")
def show_sites() -> str:
    connection = get_connection()
    overviews = [describe_site(connection, site) for site in sites.list_sites(connection)]
    return render_template("dashboard.html", overviews=overviews)


def describe_site(connection: sqlite3.Connection, site: sqlite3.Row) -> dict[str, object]:
    return {
        "site": site,
        "incident": get_open_incident(connection, site["id"]),
        "latest_check": get_latest_check(connection, site["id"]),
        "availability": get_availability(connection, site["id"], g.now),
        "strip": get_day_strip(connection, site["id"], g.now),
    }


@blueprint.get("/sites/<int:site_id>")
def show_site(site_id: int) -> str:
    connection = get_connection()
    site = find_site(site_id)
    period = request.args.get("period", "24h")
    if period not in PERIODS:
        period = "24h"
    start = g.now - PERIODS[period]
    points = get_response_points(connection, site_id, start, g.now)
    outages = get_incidents_between(connection, site_id, start, g.now)
    return render_template(
        "site_detail.html",
        overview=describe_site(connection, site),
        period=period,
        periods=PERIODS,
        points=points,
        chart=build_chart(points, outages, site["interval_seconds"], start, g.now),
        incidents=list_incidents(connection, site_id),
    )


def find_site(site_id: int) -> sqlite3.Row:
    site = sites.get_site(get_connection(), site_id)
    if site is None:
        abort(404)
    return site


@blueprint.get("/sites/new")
def show_new_site() -> str:
    form = {"interval": sites.DEFAULT_INTERVAL_MINUTES}
    return render_template("site_form.html", site=None, form=form, errors={})


@blueprint.post("/sites/new")
def add_site() -> Response | tuple[str, int]:
    errors = sites.find_form_errors(request.form)
    if errors:
        return render_template("site_form.html", site=None, form=request.form, errors=errors), 422
    site_id = sites.create_site(get_connection(), sites.parse_site_form(request.form), g.now)
    return redirect(url_for("dashboard.show_site", site_id=site_id))


@blueprint.get("/sites/<int:site_id>/edit")
def show_site_settings(site_id: int) -> str:
    site = find_site(site_id)
    form = {**dict(site), "interval": site["interval_seconds"] // 60}
    return render_template("site_form.html", site=site, form=form, errors={})


@blueprint.post("/sites/<int:site_id>/edit")
def save_site(site_id: int) -> Response | tuple[str, int]:
    site = find_site(site_id)
    errors = sites.find_form_errors(request.form)
    if errors:
        return render_template("site_form.html", site=site, form=request.form, errors=errors), 422
    sites.update_site(get_connection(), site_id, sites.parse_site_form(request.form), g.now)
    return redirect(url_for("dashboard.show_site", site_id=site_id))


@blueprint.post("/sites/<int:site_id>/pause")
def pause_site(site_id: int) -> Response:
    find_site(site_id)
    sites.pause_site(get_connection(), site_id)
    return redirect(url_for("dashboard.show_site", site_id=site_id))


@blueprint.post("/sites/<int:site_id>/resume")
def resume_site(site_id: int) -> Response:
    find_site(site_id)
    sites.resume_site(get_connection(), site_id, g.now)
    return redirect(url_for("dashboard.show_site", site_id=site_id))


@blueprint.post("/sites/<int:site_id>/delete")
def delete_site(site_id: int) -> Response:
    find_site(site_id)
    sites.delete_site(get_connection(), site_id)
    return redirect(url_for("dashboard.show_sites"))
