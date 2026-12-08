import { routeHash } from "../routes.js";

export const ivtPlace = "intermediate_value_Icc";
export const reciprocityGate = "Gate to Reciprocity: " + ivtPlace;
export const conditionalPlace = "FLT.Bosses.B1_proof";
export const fltScene = "../../topology/flt-world-3d.json";
export const fltQuest = { world: "flt", name: "FLT.Bosses.B4_proof" };
export const trainingQuest = { world: "training", name: "MathRPG.Training.add_comm'" };

const world = (id, place) => routeHash("world", { id }, new URLSearchParams(place ? { place } : {}));
const ivt = world("ivt");
const card = world("ivt", ivtPlace);
const encounter = "#/encounter/square";
const gateway = world("ivt", reciprocityGate);
const reciprocity = world("reciprocity", "Gate to IVT: " + ivtPlace);
const atlas = "#/atlas";
const fog = world(fltScene, conditionalPlace);
// The FLT raid is a layer of the FLT map (design step 2): its board and quest cards open in a panel beside it.
const board = routeHash("world", { id: fltQuest.world }, new URLSearchParams({ raid: "1" }));
const quest = routeHash("world", { id: fltQuest.world }, new URLSearchParams({ raid: "1", quest: fltQuest.name }));
const training = routeHash("quest", trainingQuest);
const workbench = routeHash("workbenchItem", trainingQuest);
const destination = hash => "a[href=" + JSON.stringify(hash) + "]";

export const lessons = [
  { title: "Move and look", steps: [
    { page: ivt, target: "#roam", action: "roam", text: "Choose free roam in the world controls." },
    { page: ivt, target: "#view", action: "move", text: "In free roam, press W, A, S or D to move, or scroll on the map." },
    { page: ivt, target: "#view", action: "look", text: "Drag on the map to look around, or focus it and press an arrow key." },
    { page: ivt, target: "#places", action: "select", text: "Pick a place from the list, then choose select place to focus it." },
  ] },
  { title: "Read a place card", steps: [
    { page: card, target: "#selection > .dim", action: "read", text: "Find the kind below the place name. This card is for the theorem intermediate_value_Icc." },
    { page: card, target: "#selection .place-texts section:has(> pre) > pre", action: "read", text: "Read the Lean statement on the intermediate_value_Icc card." },
    { page: card, target: "#selection .place-texts section:has(> pre) h3 small", action: "read", text: "Read the label beside Statement. A checked label means the printed text was checked against Lean’s statement." },
    { page: card, target: "#selection .place-texts section > a", action: "read", text: "Find the source link under Mathlib says." },
  ] },
  { title: "Play an ε–δ encounter", steps: [
    { page: encounter, target: '[data-role="prover"]', action: "prover", text: "At The Squaring Gate, choose Play as Prover." },
    { page: encounter, target: "#enc-input", action: "firstPlay", text: "Enter 1/5 as δ and choose Play. This is the first answer from The Squaring Gate’s certificate." },
    { page: encounter, target: "#enc-input", action: "finishPlay", text: "For plays two and three, divide the displayed ε by 5 and submit each answer. These are the answers from The Squaring Gate’s certificate." },
  ] },
  { title: "Take a gateway and open the atlas", steps: [
    { page: gateway, target: '#selection p:has([data-mode="travel"])', action: "read", text: "Find the destination on the gateway card. This gateway leads to Reciprocity." },
    { page: gateway, target: '#selection [data-mode="travel"]', next: reciprocity, text: "Choose Go through and wait for Reciprocity to open." },
    { page: reciprocity, target: "#atlas-button", next: atlas, text: "Open the Atlas from the world controls." },
    { page: atlas, target: '.atlas-road[aria-label^="IVT ↔ Reciprocity"]', action: "read", text: "Find the road between IVT and Reciprocity on the Atlas." },
  ] },
  { title: "Read fog and find a quest", steps: [
    { page: fog, target: "#legend .proof-fog", action: "read", text: "Find the fog symbol in the FLT legend. It marks places with unfinished proofs." },
    { page: fog, target: "#selection > ul", action: "read", text: "Read the unfinished places listed on the FLT.Bosses.B1_proof card. This is what makes that place conditional." },
    { page: fog, target: "[data-lesson-destination]", next: board, label: "Open the FLT raid board", text: "Open the FLT raid board to see quests in impact order." },
    { page: board, target: "#raid a[data-quest=" + JSON.stringify(fltQuest.name) + "]", next: quest, text: "Choose FLT.Bosses.B4_proof on the raid board." },
    { page: quest, target: ".quest-screen section > pre", action: "read", text: "Find the Lean statement on the FLT.Bosses.B4_proof quest card." },
  ] },
  { title: "Check your first proof", provider: true, steps: [
    { page: training, target: ".quest-screen section > pre", action: "read", text: "Read MathRPG.Training.add_comm'. The training statement says that adding two natural numbers in either order gives the same result." },
    { page: training, target: destination(workbench), next: workbench, text: "Open the training quest in the workbench." },
    { page: workbench, target: "#lean-proof", action: "edit", text: "Replace the editable proof with `by exact Nat.add_comm a b`. This proof uses Mathlib’s Nat.add_comm." },
    { page: workbench, target: ".workbench-code > button", action: "accepted", text: "Choose Check, or press Ctrl+Enter in the editor, and wait for Lean to accept the proof." },
  ] },
];
