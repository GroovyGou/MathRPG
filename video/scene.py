"""Manim drawing primitives for mathrpg-scene/1."""

from collections import defaultdict
from fractions import Fraction
import json
from pathlib import Path
import random

from manim import (
    Arrow, Axes, BackgroundRectangle, Dot, FadeOut, Indicate, Line, MathTex, Rectangle, Scene,
    Tex, Text, TransformMatchingTex, VGroup, VMobject, Write, config,
)

BACKGROUND = "#101923"
INK = "#eef3f9"
MUTED = "#b7c7d9"
BLUE = "#3b82c4"
AMBER = "#e0a030"
GREEN = "#77d7ac"
RED = "#ff9191"
TAIL = Fraction(2)


def rational(value):
    if not isinstance(value, str):
        raise ValueError("coordinates must be rational strings")
    return Fraction(value)


def coord(value):
    return float(rational(value))


def text(value, size, colour=INK, width=12, height=1.2, font="DejaVu Sans"):
    label = Text(value, font=font, font_size=size, color=colour, disable_ligatures=True)
    return fit(label, width, height)


def fit(label, width, height):
    factor = min(1, width / label.width if label.width else 1,
                 height / label.height if label.height else 1)
    return label.scale(factor)


class SpecScene(Scene):
    def construct(self):
        spec = json.loads(Path("spec.json").read_bytes())
        self.camera.background_color = BACKGROUND
        self.random_layout = random.Random(int(spec["seed"], 16))
        self.slots = {}
        self.axes = None
        self.bounds = None
        banner = text(spec["banner"], 22).move_to([0, -3.67, 0])
        banner.align_on_border([1, 0, 0], buff=0.30).set_z_index(100)
        self.add(banner)

        fps = int(config.frame_rate)
        if spec.get("kind") == "argument":
            self.draw_argument(spec)
            self.hold_frames(round(TAIL * fps), fps)
            return
        frame = 0
        for step in spec["steps"]:
            target = round(Fraction(step["at"]) * fps)
            self.hold_frames(target - frame, fps)
            getattr(self, f"draw_{step['op']}")(step)
            frame = target
        self.hold_frames(round(TAIL * fps), fps)

    def draw_argument(self, spec):
        def expression(tex, term=None):
            if term is None:
                parts = [tex]
            else:
                before, after = tex.split(term)
                parts = [part for part in (before, term, after) if part.strip()]
            label = MathTex(*parts, font_size=58, color=INK)
            return fit(label, 12, 3.5)

        self.add(text(spec["title"], 40, AMBER).move_to([0, 3.15, 0]))
        current = previous = None
        for step in spec["steps"]:
            tex, transform = step["tex"], step["transform"]
            kind = transform["kind"]
            caption = step["caption"]
            self.replace("caption", text(caption, 27, MUTED).move_to([0, -2.65, 0]) if caption else None)
            if kind == "write":
                written = expression(tex)
                if current is None:
                    self.play(Write(written), run_time=0.75)
                else:
                    self.play(FadeOut(current), Write(written), run_time=0.75)
                current = written
            elif kind == "replace":
                old, new = transform["from"], transform["to"]
                source, target = expression(previous, old), expression(tex, new)
                self.remove(current)
                self.add(source)
                self.play(TransformMatchingTex(source, target, key_map={old: new}), run_time=0.75)
                current = target
            elif kind == "highlight":
                term = transform["term"]
                self.remove(current)
                current = expression(tex, term)
                self.add(current)
                self.play(Indicate(current.get_part_by_tex(term, substring=False), color=AMBER), run_time=0.75)
            self.wait(1 if kind == "pause" else 0.6)
            previous = tex

    def hold_frames(self, count, fps):
        if count:
            # Cairo truncates wait duration to frames. Keep the quotient safely above the integer.
            self.wait((count + 0.01) / fps, frozen_frame=True)

    def replace(self, slot, item=None):
        old = self.slots.pop(slot, None)
        if old is not None:
            self.remove(old)
        if item is not None:
            self.slots[slot] = item
            self.add(item)

    def clear_chart(self):
        for slot in ("axes", "plot", "band", "window", "point", "refuter_note", "verdict"):
            self.replace(slot)
        self.axes = None
        self.bounds = None

    def compact_title(self):
        self.replace("title_card")
        title = self.slots.get("title")
        if title is not None:
            title.move_to([0, 3.35, 0])

    def draw_title(self, step):
        self.clear_chart()
        for slot in ("statement", "caption", "cone", "certificate"):
            self.replace(slot)
        self.replace("title", text(step["text"], 54, AMBER).move_to([0, 0.42, 0]))
        self.replace("title_card", text(step["subtitle"], 28, MUTED).move_to([0, -0.57, 0]))

    def draw_statement(self, step):
        self.compact_title()
        label = text(step["label"], 21, AMBER, height=0.26).move_to([0, 2.67, 0])
        statement = text(step["text"], 23, height=0.73, font="DejaVu Sans Mono")
        self.replace("statement", VGroup(label, statement.move_to([0, 2.12, 0])))

    def draw_caption(self, step):
        if "tex" in step:
            label = Tex(r"\parbox{340pt}{\centering " + step["tex"] + "}",
                        font_size=32, color=MUTED)
            fit(label, 12, 0.70)
        else:
            label = text(step["text"], 24, MUTED, height=0.46)
        self.replace("caption", label.move_to([0, -3.12, 0]).set_z_index(50))

    def draw_axes(self, step):
        self.compact_title()
        self.clear_chart()
        self.replace("cone")
        self.replace("certificate")
        x0, x1 = map(coord, step["x"])
        y0, y1 = map(coord, step["y"])
        if x0 >= x1 or y0 >= y1:
            raise ValueError("axes ranges must be increasing")
        self.bounds = (x0, x1, y0, y1)
        self.axes = Axes(
            x_range=[x0, x1, (x1 - x0) / 4],
            y_range=[y0, y1, (y1 - y0) / 4],
            x_length=9.2, y_length=3.45, tips=False,
            axis_config={"color": MUTED, "stroke_width": 2},
        ).move_to([0, -0.52, 0])
        self.replace("axes", self.axes.set_z_index(2))

    def draw_plot(self, step):
        points = [self.axes.c2p(coord(x), coord(y)) for x, y in step["samples"]]
        if len(points) < 2:
            raise ValueError("plot needs at least two samples")
        line = VMobject(color=BLUE, stroke_width=5).set_points_as_corners(points)
        self.replace("plot", line.set_z_index(3))

    def draw_region(self, step, axis, colour):
        if step["axis"] != axis:
            raise ValueError(f"{step['op']} requires axis {axis}")
        x0, x1, y0, y1 = self.bounds
        center = rational(step["center"])
        half = rational(step["half"])
        if half < 0:
            raise ValueError("half-width must be nonnegative")
        low, high = float(center - half), float(center + half)
        if axis == "y":
            y0, y1 = max(y0, low), min(y1, high)
        else:
            x0, x1 = max(x0, low), min(x1, high)
        if x0 >= x1 or y0 >= y1:
            self.replace(step["op"])
            return
        lower = self.axes.c2p(x0, y0)
        upper = self.axes.c2p(x1, y1)
        region = Rectangle(
            width=upper[0] - lower[0], height=upper[1] - lower[1],
            color=colour, stroke_width=1.5, fill_opacity=0.22,
        ).move_to((lower + upper) / 2)
        label = text(step["label"], 19, colour, width=2.5, height=0.26)
        if axis == "y":
            label.move_to([upper[0] + 0.15 + label.width / 2, region.get_y(), 0])
        else:
            label.move_to([region.get_x(), upper[1] - 0.21, 0])
        self.replace(step["op"], VGroup(region.set_z_index(1), label.set_z_index(4)))

    def draw_band(self, step):
        self.draw_region(step, "y", BLUE)

    def draw_window(self, step):
        self.draw_region(step, "x", AMBER)

    def draw_point(self, step):
        position = self.axes.c2p(coord(step["x"]), coord(step["y"]))
        dot = Dot(position, radius=0.07, color=INK)
        note = step["label"]
        if note.startswith("Refuter"):
            label = text(note, 43, width=13.2, height=0.55)
            self.replace("refuter_note", label.move_to([0, 1.48, 0]))
            self.replace("point", dot.set_z_index(5))
        else:
            self.replace("refuter_note")
            label = text(note, 21, width=3.1, height=0.3)
            label.move_to(position + [0.14 + label.width / 2, -0.21, 0])
            self.replace("point", VGroup(dot, label).set_z_index(5))

    def draw_verdict(self, step):
        holds = step["holds"]
        if not isinstance(holds, bool):
            raise ValueError("verdict holds must be a boolean")
        symbol, colour = ("✓", GREEN) if holds else ("✗", RED)
        if "tex" in step:
            equation = MathTex(step["tex"], font_size=36, color=colour)
            marker = text(symbol, 28, colour)
            label = fit(VGroup(marker, equation).arrange(), 12, 0.54)
        else:
            label = text(f"{symbol}  {step['text']}", 28, colour, height=0.35)
        self.replace("verdict", label.move_to([0, -2.57, 0]))

    def draw_certificate(self, step):
        self.compact_title()
        self.clear_chart()
        for slot in ("statement", "caption", "cone"):
            self.replace(slot)
        heading = text("Lean certificate", 29, AMBER).move_to([0, 1, 0])
        name = text(step["name"], 30, font="DejaVu Sans Mono").move_to([0, 0.25, 0])
        parts = [heading, name]
        if "axioms" in step:
            axioms = ", ".join(step["axioms"]) or "none recorded as dependencies"
            parts.append(text(f"Axioms: {axioms}", 23, MUTED).move_to([0, -0.55, 0]))
        self.replace("certificate", VGroup(*parts))

    def draw_cone(self, step):
        self.compact_title()
        self.clear_chart()
        self.replace("certificate")
        layers = defaultdict(list)
        for node in step["nodes"]:
            layers[rational(node["rank"])].append(node)
        if not layers:
            self.replace("cone")
            return
        path = set(step["path"])
        path_edges = {frozenset(edge) for edge in zip(step["path"], step["path"][1:])}
        positions = {}
        nodes = VGroup()
        for level, (_, row) in enumerate(sorted(layers.items())):
            self.random_layout.shuffle(row)
            fraction = level / (len(layers) - 1) if len(layers) > 1 else 0.5
            y = -2.36 + 3.56 * fraction
            spacing = min(3.2, 11.2 / len(row))
            for index, node in enumerate(row):
                x = (index - (len(row) - 1) / 2) * spacing
                name = node["name"]
                position = positions[name] = [x, y, 0]
                colour = AMBER if name in path else BLUE
                dot = Dot(position, radius=0.085, color=colour)
                label = text(name, 21, colour, width=spacing - min(0.18, spacing / 4),
                             height=0.23).move_to([x, y + 0.21, 0])
                backdrop = BackgroundRectangle(label, color=BACKGROUND, fill_opacity=1,
                                               buff=0.025)
                nodes.add(dot, backdrop, label)
        edges = VGroup()
        for source, target in step["edges"]:
            lit = frozenset((source, target)) in path_edges
            start, end = positions[source], positions[target]
            # Very short links still need a visible stroke even when arrow tips would overlap.
            distance_squared = (start[0] - end[0]) ** 2 + (start[1] - end[1]) ** 2
            colour = AMBER if lit else MUTED
            if distance_squared < 0.16:
                edge = Line(start, end, color=colour, stroke_width=2)
            else:
                edge = Arrow(start, end, color=colour, buff=0.12, tip_length=0.13,
                             stroke_width=3 if lit else 1.6)
            edge.set_opacity(1 if lit else 0.5)
            edges.add(edge)
        self.replace("cone", VGroup(edges, nodes).set_z_index(3))
