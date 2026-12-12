from flask import Blueprint, render_template, abort
from content.first_aid import FIRST_AID_TOPICS, FIRST_AID_BY_SLUG

first_aid_bp = Blueprint("first_aid", __name__)


@first_aid_bp.route("/first-aid", methods=["GET"])
def first_aid_list():
    # No login, no database. Emergency first-aid guidance must always load.
    return render_template("first_aid_list.html", topics=FIRST_AID_TOPICS)


@first_aid_bp.route("/first-aid/<slug>", methods=["GET"])
def first_aid_detail(slug):
    topic = FIRST_AID_BY_SLUG.get(slug)
    if not topic:
        abort(404)
    return render_template("first_aid_detail.html", topic=topic)
