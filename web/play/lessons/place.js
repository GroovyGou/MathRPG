import { showPlaceTexts } from "../../world3d/texts.js";
import { ivtPlace } from "./steps.js";

// The bundled IVT statement is checked in world/test_play.py against the pinned Mathlib declaration.
// It fills the lesson card when this checkout does not have the optional text shards.
export const ivtStatement = `∀ {α : Type u} [TopologicalSpace α] [ConditionallyCompleteLinearOrder α] [OrderTopology α]
  [DenselyOrdered α] {δ : Type v} [LinearOrder δ] [TopologicalSpace δ] [OrderClosedTopology δ]
  {a b : α}, a ≤ b → ∀ {f : α → δ}, ContinuousOn f (Set.Icc a b) → Set.Icc (f a) (f b) ⊆ f '' Set.Icc a b`;

export function fillLessonPlace(selection) {
  if (selection?.querySelector("h2")?.textContent !== ivtPlace) return;
  const texts = selection.querySelector(".place-texts");
  const status = texts?.querySelector('[role="status"]');
  if (!status) return;
  status.remove();
  void showPlaceTexts(texts, { name: ivtPlace }, {
    open: () => ({
      entry: {
        doc: "**Intermediate Value Theorem** for continuous functions on closed intervals, case `f a ≤ t ≤ f b`.",
        module: "Mathlib.Topology.Order.IntermediateValue",
        statement: ivtStatement,
        roundTrip: { outcome: "ok" },
      },
    }),
  });
}
