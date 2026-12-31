"""The local web interface in a real browser, on SYNTHETIC data.

These tests need Playwright, which is not a dependency of the project. They are
skipped without it. docs/TESTING.md shows the command.
"""

import json
import os
import re
import socket
import threading
import time
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
import uvicorn

from tests.unit.test_climate_files import epw
from tests.unit.test_translation import catalogue
from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.api import create_app
from wanger_greensite.interfaces.demo import create_demo
from wanger_greensite.reporting import persian

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect

ATTACK = '<img src=x onerror="window.hacked=1">'
CORNERS = "9.0000, 51.4500\n9.0012, 51.4500\n9.0012, 51.4505\n9.0000, 51.4505"


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    with playwright.sync_playwright() as engine:
        # A path is only needed where another build of Chromium is installed.
        path = os.environ.get("GREENSITE_TEST_CHROMIUM")
        chromium = engine.chromium.launch(executable_path=path)
        yield chromium
        chromium.close()


@pytest.fixture
def services(tmp_path: Path) -> Services:
    return build_services(Settings(database_url=f"sqlite:///{tmp_path}/ui.db"))


@pytest.fixture
def address(services: Services) -> Iterator[str]:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    config = uvicorn.Config(
        create_app(Settings(), services), host="127.0.0.1", port=port, log_level="error"
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started and thread.is_alive():
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def page(browser: Any, address: str) -> Iterator[Any]:
    """A page that fails the test on any script error or request to another server."""
    context = browser.new_context(base_url=address, viewport={"width": 1280, "height": 900})
    page = context.new_page()
    page.set_default_timeout(8000)
    problems: list[str] = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on(
        "console",
        lambda message: (
            problems.append(message.text)
            if message.type == "error" and "Failed to load resource" not in message.text
            else None
        ),
    )
    page.on(
        "request",
        lambda request: (
            None
            if request.url.startswith((address, "blob:"))
            else problems.append(f"Request to {request.url}")
        ),
    )
    yield page
    assert page.evaluate("window.hacked") is None
    context.close()
    assert problems == []


def no_sideways_scroll(page: Any) -> bool:
    return bool(
        page.evaluate(
            "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        )
    )


def opened(page: Any, title: str) -> Any:
    """Return the form section with this title, open."""
    panel = page.locator("details", has=page.locator("summary", has_text=title)).last
    if panel.get_attribute("open") is None:
        panel.locator("summary").first.click()
    return panel


def test_a_person_can_take_a_site_from_nothing_to_a_report(page: Any, tmp_path: Path) -> None:
    page.goto("/")
    expect(page).to_have_url(re.compile("/app/$"))
    expect(page.get_by_role("heading", name="No projects yet")).to_be_visible()

    # The server refuses the country, the message names the problem, and the input stays.
    page.get_by_label("Name", exact=True).fill(f"Synthetic {ATTACK}")
    page.get_by_label("Country").fill("Germany")
    page.get_by_role("button", name="Create project").click()
    expect(page.get_by_role("alert")).to_contain_text("ISO 3166")
    expect(page.get_by_label("Name", exact=True)).to_have_value(f"Synthetic {ATTACK}")
    page.get_by_label("Country").fill("DE")
    page.get_by_role("button", name="Create project").click()
    expect(page.get_by_role("heading", level=1)).to_have_text(f"Synthetic {ATTACK}")

    source = opened(page, "Add a source")
    source.get_by_label("Name of the source").fill("Synthetic plan")
    source.get_by_label("Kind").select_option("survey")
    source.get_by_label("This is invented data").check()
    source.get_by_text("More details (optional)").click()
    plan = tmp_path / "plan.txt"
    plan.write_bytes(b"abc")
    source.get_by_label("Source file").set_input_files(plan)
    source.get_by_label("Processing steps").fill("Scanned\n\nTraced")
    source.get_by_role("button", name="Add source").click()
    expect(page.get_by_text("Synthetic plan (survey)")).to_be_visible()
    page.get_by_text("Synthetic plan (survey)").click()
    # The published checksum of "abc" (FIPS 180-4).
    expect(page.get_by_text("SHA-256 ba7816bf8f01cfea414140de5dae2223")).to_be_visible()
    expect(page.get_by_role("listitem").filter(has_text=re.compile("^Traced$"))).to_be_visible()

    site = opened(page, "Add a site")
    site.get_by_label("Name", exact=True).fill("Invented field")
    site.get_by_label("Time zone").fill("Europe/Berlin")
    site.get_by_role("button", name="Add site").click()
    expect(page.get_by_role("heading", name="No boundary yet")).to_be_visible()

    page.get_by_role("link", name="Add boundary").click()
    page.get_by_label("Or type the corners").fill("9.0, 51.45\n9,0012 51.45")
    page.get_by_role("button", name="Save boundary").click()
    expect(page.get_by_role("alert")).to_contain_text("Corner 2")
    page.get_by_label("Or type the corners").fill(CORNERS)
    page.get_by_role("button", name="Check without saving").click()
    expect(page.get_by_role("heading", name="Check only")).to_be_visible()
    page.get_by_label("How it is known").select_option("estimated")
    page.get_by_label("Position uncertainty", exact=True).fill("0,1")
    page.get_by_label(re.compile("Synthetic plan")).check()
    page.get_by_role("button", name="Save boundary").click()
    expect(page.get_by_role("img", name="Plan of the site boundary")).to_be_visible()
    expect(page.get_by_text("Standard 0.1 m")).to_be_visible()

    page.get_by_role("link", name="Data", exact=True).click()
    observation = opened(page, "Add an observation")
    observation.get_by_label("What").select_option("elevation")
    observation.get_by_label("Value", exact=True).fill("101.5")
    observation.get_by_label("How it is known").select_option("measured")
    observation.get_by_label(re.compile("Synthetic plan")).check()
    observation.get_by_role("button", name="Add observation").click()
    expect(page.get_by_role("alert")).to_contain_text("method")
    observation.get_by_label("Method").fill("Invented levelling")
    observation.get_by_label("When (UTC)").fill("2026-03-02T09:30")
    observation.get_by_label("How it is known").select_option("estimated")
    observation.get_by_label("Uncertainty: kind").select_option("interval")
    observation.get_by_label("Uncertainty", exact=True).fill("101.2")
    observation.get_by_label("Upper limit").fill("101.9")
    observation.get_by_role("button", name="Add observation").click()
    expect(page.get_by_role("alert")).to_contain_text("What the limits mean")
    observation.get_by_label("What the limits mean").fill("Invented range")
    observation.get_by_role("button", name="Add observation").click()
    expect(page.get_by_text("2 Mar 2026, 09:30 UTC")).to_be_visible()
    expect(page.get_by_text("101.2 m to 101.9 m")).to_be_visible()
    series = opened(page, "Type a climate series")
    series.get_by_label("Name", exact=True).fill("Invented days")
    series.get_by_label("Variable").select_option("air_temperature")
    series.get_by_label("Each sample is").select_option("mean")
    series.get_by_label("Unit", exact=True).select_option("degC")
    series.get_by_label("Start of the first sample").fill("2026-01-05T00:00")
    series.get_by_label("UTC offset").fill("+01:00")
    series.get_by_label("Minutes between").fill("1440")
    series.get_by_label("Where it was measured").fill("Nowhere")
    series.get_by_label("How it is known").select_option("estimated")
    series.get_by_label("Samples", exact=True).fill("2.5\n\n4\n5")
    series.get_by_label(re.compile("Synthetic plan")).check()
    series.get_by_text("More details (optional)").click()
    series.get_by_label("Latitude of the station").fill("51.4")
    series.get_by_label("Height above ground", exact=True).fill("2")
    series.get_by_label("Uncertainty of each sample: kind").select_option("expanded")
    series.get_by_label("Uncertainty of each sample", exact=True).fill("0.4")
    series.get_by_role("button", name="Add climate series").click()
    expect(page.get_by_role("alert")).to_contain_text("both latitude and longitude")
    series.get_by_label("Longitude of the station").fill("9")
    series.get_by_role("button", name="Add climate series").click()
    expect(page.get_by_text("±0.4 K (k = 2)")).to_be_visible()
    expect(page.get_by_text("51.400000°, 9.000000°")).to_be_visible()
    expect(page.get_by_role("img", name=re.compile("Invented days: 4 samples"))).to_be_visible()
    expect(page.get_by_text("5 Jan 2026, 00:00 UTC+01:00 to 9 Jan 2026")).to_be_visible()

    weather = tmp_path / "synthetic.epw"
    weather.write_text(epw(years=(2004, 1998)), encoding="utf-8")
    imported = opened(page, "Import a weather file")
    imported.get_by_label("Weather file (EPW)").set_input_files(weather)
    imported.get_by_label("How it is known").select_option("estimated")
    imported.get_by_label(re.compile("Synthetic plan")).check()
    imported.get_by_role("button", name="Import weather file").click()
    expect(page.get_by_role("alert")).to_contain_text("nominal year")
    imported.get_by_label("Nominal year").fill("2027")
    imported.get_by_role("button", name="Import weather file").click()
    chart = page.get_by_role("img", name=re.compile("Daily mean temperature, Nowhere, XXX"))
    expect(chart).to_be_visible()
    measured = tmp_path / "table.csv"
    measured.write_text("time;rain\n2026-01-01;1,5\n2026-01-02;0\n", encoding="utf-8")
    imported = opened(page, "Import a table")
    imported.get_by_label("Table (CSV)").set_input_files(measured)
    for label, text in (
        ("Column with the times", "time"),
        ("Column with the samples", "rain"),
        ("UTC offset of the times", "+01:00"),
        ("Name", "Invented rain"),
        ("Where it was measured", "Nowhere"),
    ):
        imported.get_by_label(label, exact=True).fill(text)
    imported.get_by_label("Variable").select_option("precipitation")
    imported.get_by_label("Each sample is").select_option("total")
    imported.get_by_label("Unit", exact=True).select_option("mm")
    imported.get_by_label("How it is known").select_option("estimated")
    imported.get_by_label(re.compile("Synthetic plan")).check()
    imported.get_by_role("button", name="Import table").click()
    expect(page.get_by_role("img", name=re.compile("Invented rain: 2 samples"))).to_be_visible()

    page.get_by_role("link", name="Scenarios", exact=True).click()
    for name, length in (("Long", "40"), ("Short", "20")):
        scenario = opened(page, "Add a scenario")
        scenario.get_by_label("Name", exact=True).fill(name)
        scenario.get_by_label("Building length", exact=True).fill(length)
        scenario.get_by_label("Building width", exact=True).fill("12")
        scenario.get_by_label("Number of floors", exact=True).fill("3")
        scenario.get_by_label("Floor-to-floor height", exact=True).fill("3")
        scenario.get_by_label("Why these values").fill("Invented")
        scenario.get_by_role("button", name="Add scenario").click()
        expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
    for index, area in enumerate(("480 m²", "240 m²")):
        page.get_by_role("button", name="Analyse").nth(index).click()
        expect(page.get_by_role("cell", name=area).first).to_be_visible()
        page.get_by_role("link", name="Scenarios", exact=True).click()

    page.get_by_text("Score with your own criteria").click()
    page.get_by_label("Result", exact=True).select_option("footprint_area")
    page.get_by_label("Value that scores 0").fill("600")
    page.get_by_label("Value that scores 1").fill("100")
    page.get_by_label("Why it matters").fill("Less sealed ground")
    page.get_by_role("button", name="Add criterion").click()
    page.get_by_role("button", name="Compare", exact=True).click()
    table = page.get_by_role("region", name="Comparison of scenarios")
    expect(table.get_by_role("row", name=re.compile("Footprint area"))).to_contain_text("-240 m²")
    scores = page.get_by_role("region", name="Scores")
    expect(scores.get_by_role("row", name=re.compile("Long"))).to_contain_text("0.24")

    page.get_by_role("link", name="Analysis", exact=True).click()
    run = opened(page, "Run an analysis")
    run.get_by_label("Sun position at").fill("2026-06-21T13:00")
    run.get_by_label("Heating base temperature", exact=True).fill("18")
    run.get_by_role("button", name="Run analysis").click()
    expect(page.get_by_text("sun at 21 Jun 2026, 13:00 UTC+02:00")).to_be_visible()
    sky = page.get_by_role("img", name=re.compile("Path of the sun"))
    sky.hover()
    expect(page.locator(".tip:visible")).to_contain_text("from north")

    page.get_by_role("link", name="Findings", exact=True).click()
    expect(page.get_by_role("heading", name="Missing information")).to_be_visible()

    page.get_by_role("link", name="Report", exact=True).click()
    report = page.locator(".report")
    expect(report).to_contain_text("SYNTHETIC DATA.")
    expect(report).to_contain_text(ATTACK)
    page.emulate_media(media="print", color_scheme="dark")
    assert page.evaluate("getComputedStyle(document.body).color") == "rgb(19, 33, 45)"
    page.emulate_media(media="screen")
    with page.expect_download() as saved:
        page.get_by_role("button", name="Download Markdown").click()
    assert saved.value.suggested_filename == "Invented-field.md"

    page.get_by_role("navigation", name="You are here").get_by_role("link").last.click()
    with page.expect_download() as saved:
        page.get_by_role("button", name="Export project").click()
    copy = tmp_path / "copy.json"
    saved.value.save_as(copy)
    opened(page, "Delete project").get_by_label("Type the project name").fill("wrong")
    page.get_by_role("button", name="Delete permanently").click()
    expect(page.get_by_role("alert")).to_be_visible()
    page.get_by_label("Type the project name").fill(f"Synthetic {ATTACK}")
    page.get_by_role("button", name="Delete permanently").click()
    expect(page.get_by_role("heading", name="No projects yet")).to_be_visible()

    opened(page, "Import a project").get_by_label("Exported project").set_input_files(copy)
    page.get_by_role("button", name="Import", exact=True).click()
    page.get_by_role("link", name="Invented field").click()
    expect(page.get_by_role("img", name="Plan of the site boundary")).to_be_visible()


def test_an_edit_never_overwrites_a_newer_value(page: Any, services: Services) -> None:
    site = services.sites.get(create_demo(services))
    page.goto(f"/app/#/site/{site.id}")
    editor = opened(page, "Edit site")
    services.sites.update(site.id, {"time_zone": "Europe/Paris"}, site.version)
    editor.get_by_label("Where it is", exact=True).fill("Changed here")
    editor.get_by_role("button", name="Save").click()
    expect(page.get_by_role("definition").filter(has_text="Changed here")).to_be_visible()
    # The other field was changed elsewhere in the meantime and is kept.
    assert services.sites.get(site.id).time_zone == "Europe/Paris"

    editor = opened(page, "Edit site")
    now = services.sites.get(site.id)
    services.sites.update(site.id, {"location_description": "Changed elsewhere"}, now.version)
    editor.get_by_label("Where it is", exact=True).fill("Lost?")
    editor.get_by_role("button", name="Save").click()
    expect(page.get_by_role("alert")).to_contain_text("reload the page")
    expect(editor.get_by_label("Where it is", exact=True)).to_have_value("Lost?")
    assert services.sites.get(site.id).location_description == "Changed elsewhere"


@pytest.mark.parametrize(("width", "scheme"), [(360, "light"), (768, "dark"), (1280, "dark")])
def test_every_page_fits_and_marks_synthetic_data(
    browser: Any, page: Any, services: Services, width: int, scheme: str
) -> None:
    site = services.sites.get(create_demo(services))
    page.set_viewport_size({"width": width, "height": 800})
    page.emulate_media(color_scheme=scheme)
    pictures = os.environ.get("GREENSITE_TEST_PICTURES")
    addresses = ["", f"project/{site.project_id}"] + [
        f"site/{site.id}/{name}"
        for name in ("", "boundary", "data", "scenarios", "analysis", "findings", "report")
    ]
    for number, path in enumerate(addresses):
        page.goto(f"/app/#/{path.rstrip('/')}")
        expect(page.locator("main[aria-busy]")).to_have_count(0)
        expect(page.get_by_role("heading", level=1).first).to_be_visible()
        assert no_sideways_scroll(page), (path, width)
        assert page.get_by_role("alert").count() == 0
        if path:
            expect(page.get_by_text(re.compile("synthetic", re.I)).first).to_be_visible()
        unlabelled = page.evaluate(
            """[...document.querySelectorAll("input, select, textarea")].filter(
                (i) => !i.labels.length && !i.ariaLabel).map((i) => i.name)"""
        )
        assert unlabelled == [], path
        if pictures:
            page.screenshot(path=f"{pictures}/{width}-{number}.png", full_page=True)


def test_browser_modules_read_input_and_refuse_guesses(page: Any) -> None:
    page.goto("/app/")
    results = page.evaluate(
        """async () => {
            const input = await import("/app/boundary.js");
            const draw = await import("/app/draw.js");
            const dom = await import("/app/dom.js");
            const attempt = (action) => {
                try { return action(); } catch (e) { return e.message; }
            };
            const series = { start: "2026-01-01T00:00:00-03:30", interval_minutes: 90 };
            return {
                closed: input.cornersToGeojson("0 0\\n1;0\\n1,1").coordinates[0],
                kept: input.cornersToGeojson("0 0\\n1 0\\n1 1\\n0 0").coordinates[0].length,
                two: attempt(() => input.cornersToGeojson("0 0\\n1 1")),
                samples: input.readSamples("1\\n\\n-2.5\\n-\\n0"),
                word: attempt(() => input.readSamples("1\\nx")),
                scale: [170, 99, 20, 0.7].map(draw.roundLength),
                time: draw.sampleTime(series, 1),
                numbers: [0, 0.00001234, 0.5, 12.3456, 4003.2, 2e9, -0.25].map(dom.number),
                moment: dom.moment("2026-06-21T13:05:00+02:00"),
            };
        }"""
    )
    assert results == {
        "closed": [[0, 0], [1, 0], [1, 1], [0, 0]],
        "kept": 4,
        "two": "A boundary needs at least three corners.",
        "samples": [1, None, -2.5, None, 0],
        "word": 'Sample 2 is not a number: "x". Use a decimal point.',
        "scale": [100, 50, 20, 0.5],
        "time": "2026-01-01T01:30:00-03:30",
        "numbers": ["0", "1.234e-5", "0.5", "12.35", "4,003", "2.000e+9", "-0.25"],
        "moment": "21 Jun 2026, 13:05 UTC+02:00",
    }


def test_problems_are_explained(page: Any, address: str) -> None:
    page.goto("/app/#/site/unknown")
    expect(page.get_by_role("alert")).to_be_visible()
    page.get_by_role("link", name="Go to all projects").click()
    expect(page.get_by_role("heading", name="No projects yet")).to_be_visible()
    page.route("**/api/v1/projects", lambda route: route.abort())
    page.get_by_label("Name", exact=True).fill("Kept")
    page.get_by_role("button", name="Create project").click()
    expect(page.get_by_role("alert")).to_contain_text("GreenSite does not answer")
    expect(page.get_by_label("Name", exact=True)).to_have_value("Kept")
    answer = page.request.post(
        f"{address}/api/v1/projects",
        headers={"Origin": "https://example.org", "Content-Type": "application/json"},
        data=json.dumps({"name": "From elsewhere"}),
    )
    assert answer.status == 403


def test_persian_pages_read_from_right_to_left(
    browser: Any, address: str, services: Services
) -> None:
    site = services.sites.get(create_demo(services))
    context = browser.new_context(base_url=address, viewport={"width": 1280, "height": 900})
    page = context.new_page()
    page.set_default_timeout(8000)
    page.goto(f"/app/#/site/{site.id}")
    page.get_by_role("button", name="فارسی").click()
    expect(page.locator("html")).to_have_attribute("dir", "rtl")
    expect(page.locator("html")).to_have_attribute("lang", "fa")
    pictures = os.environ.get("GREENSITE_TEST_PICTURES")
    paths = ["", f"project/{site.project_id}"] + [
        f"site/{site.id}/{name}"
        for name in ("", "boundary", "data", "scenarios", "analysis", "findings", "report")
    ]
    for width in (1280, 360):
        page.set_viewport_size({"width": width, "height": 900})
        for number, path in enumerate(paths):
            page.goto(f"/app/#/{path.rstrip('/')}")
            expect(page.locator("main[aria-busy]")).to_have_count(0)
            expect(page.get_by_role("heading", level=1).first).to_be_visible()
            assert no_sideways_scroll(page), (path, width)
            assert page.get_by_role("alert").count() == 0
            if pictures:
                page.screenshot(path=f"{pictures}/fa-{width}-{number}.png", full_page=True)
    expect(page.locator(".report")).to_have_css("direction", "rtl")
    expect(page.locator(".report")).to_contain_text("گزارش امکان‌سنجی زمین")
    # The browser and the report writer translate every text of the server alike.
    texts = [re.sub(r"\{(\d)\}", r"value \1", text) for text in catalogue()["texts"]]
    texts += [f"{first} {second}" for first, second in pairwise(texts)] + ["site_area: Unknown."]
    in_browser = page.evaluate(
        """async (texts) => {
            const { server } = await import("/app/language.js");
            return texts.map(server);
        }""",
        texts,
    )
    assert in_browser == [persian.translate(text) for text in texts]
    # A form still sends the codes that the server expects.
    page.goto("/app/")
    form = page.locator("details").filter(has_text="پروژهٔ جدید").last
    if form.get_attribute("open") is None:
        form.locator("summary").click()
    form.get_by_label("نام", exact=True).fill("زمین نمونه")
    form.get_by_label("کشور").fill("Iran")
    form.get_by_role("button", name="ایجاد پروژه").click()
    expect(page.get_by_role("alert")).to_contain_text("کشور باید یک کد دوحرفی")
    form.get_by_label("کشور").fill("IR")
    form.get_by_role("button", name="ایجاد پروژه").click()
    expect(page.get_by_role("heading", level=1, name="زمین نمونه")).to_be_visible()
    page.get_by_role("button", name="English").click()
    expect(page.locator("html")).to_have_attribute("dir", "ltr")
    context.close()


def test_the_language_of_the_browser_is_the_first_choice(browser: Any, address: str) -> None:
    context = browser.new_context(base_url=address, locale="fa-IR")
    page = context.new_page()
    page.goto("/app/")
    expect(page.get_by_role("heading", level=1)).to_have_text("پروژه‌ها")
    context.close()
