"""Write world/fixtures/demo/tiny.demo.json: a tiny proof session, built with world/demo.py's Recorder.

    python3 world/fixtures/demo/make_fixture.py

Deterministic: the server times are fixed strings, the AI prompt and response are short placeholder texts (stored
by hash only), and the goal-state texts are written by hand in Lean's pretty-printed style.
"""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
spec = importlib.util.spec_from_file_location("demo", ROOT / "world" / "demo.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)

PATH = "Tiny.lean"
START = """theorem two_add_two : 2 + 2 = 4 := by
  sorry

theorem em_demo (p : Prop) : p ∨ ¬p := by
  sorry
"""
STEP1 = START.replace("4 := by\n  sorry", "4 := by\n  rfl", 1)
STEP2 = STEP1.replace("¬p := by\n  sorry", "¬p := by\n  exact Classical.em p", 1)


def build():
    r = demo.Recorder("fixture-tiny-0001", "fixture-member", {PATH: START})
    r.read(PATH, START)
    r.tactic(PATH, "two_add_two", "simp only []", "⊢ 2 + 2 = 4", None, "simp made no progress")
    r.tactic(PATH, "two_add_two", "rfl", "⊢ 2 + 2 = 4", "no goals")
    r.edit(PATH, STEP1)
    r.witness("2026-11-23T10:00:00Z")
    r.ai("hint", "example-model", "0", "prompt: em_demo, goal ⊢ p ∨ ¬p", "response: try Classical.em")
    r.tactic(PATH, "em_demo", "exact Classical.em p", "p : Prop\n⊢ p ∨ ¬p", "no goals")
    r.edit(PATH, STEP2)
    r.encounter("eps-delta-1", "choose δ = ε / 2", demo.sha256("encounter state after move 1"))
    r.end()
    r.witness("2026-11-23T10:05:00Z")
    return r.demo()


if __name__ == "__main__":
    demo.dump(build(), HERE / "tiny.demo.json")
    print("wrote", HERE / "tiny.demo.json")
