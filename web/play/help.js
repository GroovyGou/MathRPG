export const topics = {
  game: ["How the game works", `<p>Every definition and theorem of Mathlib is a place. A road joins two places when
    one stands on the other. A place's height is its rank: the length of the longest chain of places below it. A
    world is one well-known result with everything it stands on, and the atlas is the map of all worlds.</p>
    <p>Only the Lean kernel decides what is proved. Rank and roads come from Lean's own data at a pinned Mathlib.
    Left-right, colours and the atlas positions are frames: choices that could have been made otherwise. Map facts,
    in each map's top-left corner, says what they mean in the current view. Rank counts the longest chain, not
    difficulty.</p>
    <p>You can walk the maps, read place cards, play ε–δ encounters, follow raids and lessons, and read the stories
    that test which claims survive a change of frame. Checking a proof, typesetting a PDF and rendering a video need
    a check provider.</p>
    <ul><li><a href="../../docs/how-the-game-works.md">How the game works, in full</a></li></ul>`],
  words: ["Words of the game", `<p>Five words carry the whole game.</p>
    <dl class="glossary">
      <dt>World</dt><dd>A well-known result of mathematics with every definition and theorem it stands on.</dd>
      <dt>Place</dt><dd>One definition or theorem of a Lean library, as Lean checked it.</dd>
      <dt>Road</dt><dd>A link between two places: one stands on the other. On the atlas, a road joins two worlds.</dd>
      <dt>Fog</dt><dd>A place whose proof is not finished in Lean, or not in Mathlib at this pin.</dd>
      <dt>Quest</dt><dd>An open place of a big proof: closing it turns the places above it into proved places.</dd>
    </dl>
    <p>And the parts of the game you will meet.</p>
    <dl class="glossary">
      <dt>Atlas</dt><dd>The map of all worlds and the roads between them. M opens it.</dd>
      <dt>Gateway</dt><dd>A place two worlds share. Go through it to reach the same place in the other world.</dd>
      <dt>Raid</dt><dd>A big formal proof with open quests, shown as a layer of its world's map.</dd>
      <dt>Encounter</dt><dd>An ε–δ game: play the Prover or the Refuter, and see which side Lean says wins.</dd>
      <dt>Lesson</dt><dd>A few short guided steps, from moving on the map to checking your first proof.</dd>
      <dt>Workbench</dt><dd>Where you write a Lean proof, notes in LaTeX and a video scene.</dd>
      <dt>Journal</dt><dd>Your saved proofs, notes and videos.</dd>
    </dl>
    <p>Only the Lean kernel decides what is proved.</p>`],
  controls: ["Controls", `<p>Use Tab to move between controls and Enter to follow links. Drag to turn the map and
    use the wheel to zoom in orbit mode. On the map, use arrow keys to look and + or − to zoom.</p>
    <p>In free roam, W A S D move, Q and E move down and up, and Shift speeds you up. Click a place to select it
    or double-click to enter. Escape clears the selection. Use 1, 2, 3 or 0 to change its depth.
    Backspace goes back and M opens the atlas.</p>
    <p>The key left of 1 opens the console on every screen. It runs only the game's own commands (help, open, go,
    find, where, facts, camera, draw, view, lab, history, clear); type help for the list. Esc closes it.</p>
    <p>On the map, Tab switches between orbit and free roam; Shift+Tab leaves the map. Hold Z to move much
    more slowly. The View button opens the camera switch, Speed (the base speed), Layout, Colour by, Road flow,
    Gates, Whole proof (in a world that has one) and Map facts; Esc closes it. Map facts, in the map's top-left
    corner, says what height, left-right and colour mean in the current view, with the frame rate. The Key button, or L or I, shows or hides the key: what the shapes and colours
    mean and what this world shows. G shows or hides the gateway rings and T the tools drawer with the
    workbench and journal. Enter place and select place appear once you choose a place. In the atlas,
    V switches between the flat and the 3D map.</p>
    <p>With Whole proof on (in View, or World detail in the settings), a world that has a whole-proof file
    offers to load it: its places are added as small dim points without roads. Find them with the place search and
    click one to see its name and rank.</p>`],
  symbols: ["Shapes, colours and roads", `<p>Cubes mark definitions. Prisms mark structures and classes.
    Theorems are usually round, with peaks in some older worlds. Slabs mark axioms or bedrock.</p>
    <p>Read the world legend for its colours. District colours group places, while foundation colours show
    size or dominant area. A dashed focus road leads to a place this one stands on. A solid road leads to
    a place that uses it. The gold chain traces a longest path downward.</p>`],
  kinds: ["Lean kinds", `<p>Read the kind on each place card. Lean supplies the declaration kind.
    Labels such as Definition, Proposition and Axiom describe what Lean records for that declaration.
    A position on the map or the shape of a place cannot establish a new kind.</p>`],
  fog: ["Fog and conditional places", `<p>Fog marks a place whose proof contains a placeholder (<code>sorry</code>).
    A dashed outline marks a place proved using a fogged place. Its result depends on the missing proof.</p>`],
  gateways: ["Gateways", `<p>A ring can mark a gateway. Select it and choose Go through to reach the same
    declaration in another world. Use Backspace to return. Atlas roads show what worlds share.
    Dashed atlas roads show previews.</p>`],
  layouts: ["Layouts and compass", `<p>Switch layouts to see a different arrangement of the same declarations.
    Height keeps its meaning as rank, the longest chain below a place. The compass layout gives the map
    directions based on its mathematical features. Read the compass labels in the world.</p>`],
  workbench: ["Workbench, LaTeX and videos", `<p>The workbench has three tools. The Lean editor colours the
    source, matches brackets and turns abbreviations such as <code>\\to</code> or <code>\\R</code> into symbols
    when you press Space. The notes pane takes LaTeX and draws a preview in the browser as you type. The scene
    editor builds an argument scene, step by step, and plays a preview of it. The menu at the top of the
    workbench shows one tool at a time (Lean, Notes, Video) or all of them; the other tools keep your work.
    An address such as <code>#/workbench?tool=notes</code> opens one tool directly.</p>
    <p>The notes preview is drawn in the browser as one continuous page, an approximation of LaTeX. Typeset
    runs real LaTeX and shows at most 20 pages. A video is a picture, not a proof.</p>
    <p>Checking a proof with Lean, typesetting the notes as a PDF with real LaTeX and rendering a scene as a
    video with Manim run on a check provider: the one in your own copy of MathRPG. Without a provider, as on
    the public demo site, everything still works in the browser except those three buttons, and you can
    download your Lean file, your notes and your scene to use them in a copy.</p>
    <p>The journal lists the proofs a provider saved, and the scratch work of this browser tab.</p>`],
  runs: ["Run categories", `<p>Choose Human for work without AI help, AI-assisted for work you direct with AI
    help, and Automated for runs carried out by a program or agent. These categories record who or what
    did the work. Lean checks the proof in every category.</p>`],
  sources: ["Sources and licences", `<p>MathRPG builds maps from declarations and dependencies in Lean libraries.
    The world files identify their sources and pins.</p>
    <ul><li><a href="../../THIRD_PARTY.md">Third-party sources and licences</a></li>
    <li><a href="../../topology/atlas.json">Atlas provenance and world pins</a></li>
    <li><a href="../../rank/texts-manifest.json">Mathlib text provenance</a></li>
    <li><a href="../../rank/flt.json">FLT measurement source</a></li></ul>`],
};
