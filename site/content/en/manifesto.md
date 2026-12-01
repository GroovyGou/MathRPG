# Playing Mathematics

*From the classroom to the crisis of mathematical practice.*
*The manifesto of MathRPG: Army of Truth. Draft 2, 22 November 2026, revised 28 and 30 November 2026. Part of an experimental proposal to the Lean community; features marked "planned" do not exist yet.*

> Mathematics (the romantic era) is dead, and we have killed it.

*"The romantic era" is Terence Tao's phrase. In a Numberphile interview ("No More Heroes", October 2026) he described
mathematics leaving the age of heroes for an industrial era of large teams, and machines. He is not responsible for
how we use his words. We mean the end of one picture of mathematics, the lone genius and the certainty that needed no
check. We do not mean the end of mathematics.*

---

## Part I: Why we write

### 1. The oldest certainty

For most of human history, mathematics has stood closer to the divine than any other kind of knowledge.
- The Pythagoreans made number the substance of the world.
- Plato put the forms of geometry above the shadows of the senses.
- When Cantor reached the absolute infinite, he looked for its meaning in theology.
- Kronecker's remark that God made the integers and everything else is the work of man is still quoted.
- An equation, Ramanujan is reported to have said, means nothing to him unless it expresses a thought of God.
- Erdős spoke of "The Book", in which God keeps the most beautiful proofs.

The most rigorous of mathematicians carried the bridge to the end. Gödel left an ontological proof of the existence of God in modal logic, and in our century it has been checked by machines. Christoph Benzmüller and Bruno Woltzenlogel Paleo formalised it in the proof assistant Isabelle/HOL. Automated provers confirmed that the axioms of Dana Scott's version are consistent, and also that they entail *modal collapse*, the consequence Sobel had pointed out: everything that is true is necessarily true. Even a proof about God can now be read by a machine, line by line, and its hidden costs found.

None of this is a claim about God. It is a claim about mathematics: for millennia people have treated it as the place where certainty lives outside us, waiting to be found.

### 2. Proofs outside us

That old feeling has a name, *Platonism*. The objects and truths of mathematics exist independently of us; we discover them, we do not make them. The difficulty was always the bridge: if the truths are out there, how does a human mind come to know them? The traditional answer was proof, followed step by step by a mind that understands it.

The question returns now in a new form. A machine can produce a proof that a kernel accepts and that no human has read or understood. Such a proof is, quite literally, a mathematical object outside us. It is correct and verified, and it is not yet *known* in the old sense, because no mind has passed through it. The distance between **a proof that is checked** and **a proof that is understood** is the Platonist's gap, made concrete.

Mathematicians have long known that proof has two lives:
- **The social life.** G. H. Hardy wrote that, strictly, there is no such thing as mathematical proof: proofs are "gas", rhetorical flourishes designed to affect psychology. A line attributed to Mark Kac says that a proof is what convinces a reasonable man, and a rigorous proof is what convinces an unreasonable one. Yuri Manin put it that a proof becomes a proof only after the social act of accepting it as one. For centuries a proof was, in the end, made to convince a human being.
- **The formal life.** A kernel convinces no one; it only checks.

Today the two lives come apart. A machine can produce a proof that is perfectly checked and convinces nobody, because nobody has read it.

We do not think this gap is a disaster. It is a division of labour. The kernel answers "is it proved?". People answer "why is it true, and what does it let us see?". The game is built on that division: the kernel decides what is land, and people turn land into understanding.

### 3. Platonist about the objects, intuitionist about knowledge

**The tension.** This project starts from a Platonist premise: a proof is "out there", correct before anyone reads it. What it asks of people is the opposite. A result counts as knowledge only when a mind has built it. On the map:
- land is only what has been proved;
- fog does not mean "secretly true", it means "not yet decided";
- credit goes to the person who constructs the understanding.

That is much closer to L. E. J. Brouwer than to Plato.
- For Brouwer, mathematics is a construction of the mind, and a statement is true only when a construction proves it.
- Heyting and Kolmogorov turned this into a reading of the logical signs (the BHK interpretation): a proof of "A or B" is a proof of one of them, together with which one.
- Michael Dummett later argued that the meaning of a mathematical statement lies in what would count as its proof.

The game's kernel plays exactly that role: it is what counts as proof.

**The tension is old, and it is not settled.**
- **The 1920s.** The foundational crisis set Brouwer's intuitionism against Hilbert's programme. Hilbert wanted to keep classical mathematics, "Cantor's paradise", and secure it by finite, checkable proofs about formal systems.
- **The outcome.** Formal proof came out of that dispute, and with it the possibility of machines that check. Neither side won.
- **Today.** Most working mathematicians reason classically and speak of their objects as if they existed, while they treat a result as known only when a proof exists that others can follow.

**The tension lives inside Lean itself.**
- **The core is constructive.** Lean's kernel is a dependent type theory with inductive types (a variant of the Calculus of Inductive Constructions), a relative of Martin-Löf's constructive type theory. By the Curry–Howard correspondence a proof is a program, and a proof of "there exists" carries its witness.
- **The classical part is an axiom.** Lean adds the axiom of choice (`Classical.choice`); from it and two other axioms, the law of excluded middle follows as a theorem, by Diaconescu's argument.
- **So every proof checked in Lean sits somewhere on this line.** Some proofs use no classical axiom at all and are constructive in the type-theoretic sense (Brouwer's intuitionism asks more); others need choice.

**What the game does with it: it shows the tension, and does not resolve it.**
- **Every place shows the axioms its proof uses**, down to the bottom (§18).
- **A proof that avoids choice will be a route in its own category** (planned), credited separately. Constructive mathematics is not a lesser board; it is a different one.
- **Fog is described neutrally.** A Platonist reads fog as truth not yet seen; an intuitionist reads it as truth not yet made. The map says only what is the case: "not yet proved in Lean".
- **The kernel answers whether something is proved in the system; people answer why.** That division of labour is the working compromise between the two stances. The machine keeps the Platonist's objects; the human keeps the intuitionist's understanding.

We hold both: **Platonist about the objects, intuitionist about knowledge**. We think the tension is productive, and that a community of players will keep it open better than we could close it.

### 4. The knowledge that travels

Imagine going back in time to a society with none of our instruments. What could we teach them that they could check for themselves, without trusting us? Perhaps only mathematics. Every other science needs instruments, data or our word. A proof needs only a mind willing to follow it.

That is still true, and it is the reason this project exists. Mathematics is the one body of knowledge that can be passed on *without trust*. Yet in practice we have made it depend on trust:
- on referees who cannot read everything;
- on the authority of names;
- on the claim that "the experts have checked".

We want it to travel again, to any mind, and now to any machine, without trust.

### 5. A mechanical judge, and its limits

Why can a machine be such a judge? The answer goes back to the same crisis that gave us formal proof.
- In 1936 Church and Turing, answering Hilbert's question about mechanical decision, made precise what "mechanical" means.
- The **Church–Turing thesis** says that what any person can compute by following rules, a Turing machine can compute. Checking a formal proof is exactly such rule-following.
- So when a kernel accepts a proof, it does what any patient person could do, and no more.

The same work set the limits:
- Gödel showed that no consistent system of this kind proves every truth about the numbers;
- Turing showed that some questions have no mechanical answer at all.

Some statements may never be proved or refuted. That is not what fog on our map marks: fog is a place whose proof is not finished in the library at its pinned version. We draw it honestly, not as a failure, but as the shape of what is still open.

The game itself is a computable object. Every world, every rank, every realm and every measurement in it is produced by programs anyone can run again. Nothing on the map is a matter of opinion except the frames we declare (layout, cut, tie-break, threshold) and what we label as a reading, an interpretation.

### 6. The crisis now

Mathematics has been in crisis before. A century ago its foundations shook, and formal proof came out of that crisis. The crisis today is one of **practice**, not of foundations:
- proofs too long or too specialised for any one person to check;
- referees asked to vouch for work they cannot fully read;
- claimed proofs that stay disputed for years;
- fields that no longer understand each other;
- a profession whose credit system, the paper and the journal, rewards the publication more than the verified contribution.

Into this situation machines have begun to produce proofs. If we keep the old arrangement, the gap between what is claimed and what is understood will only grow.

### 7. Bourbaki's need, again

In the 1930s a group of young French mathematicians writing as Nicolas Bourbaki felt that mathematics had become a babel of local languages. They set out to rewrite it on one foundation, in one architecture of structures, in one rigorous style. Their *Éléments* changed how mathematics was written for half a century.

The same need is felt today, and it is being met in a new way. Libraries of formal mathematics such as Mathlib are, in effect, a new Bourbaki. They are written not by a dozen people but by hundreds, and checked by machine. They come with a new vocabulary: names such as `intermediate_value_Icc`, conventions for how statements are phrased, and a new kind of "house style".

Every such project creates **jargon**, and jargon decides who can enter. Our game adds its own words: place, realm, route, fog, junction, raid. We hold them to one rule:
- where a game word clashes with an established mathematical meaning, we say so and define it;
- where a game word and a mathematical word coincide, we say so and keep it.

A "realm" is the smallest open set around a point in the order's Alexandrov topology. "Rank" is exactly the height of an element in an order. We would rather lose a nice word than mislead a mathematician.

### 8. Mathematics as group work

The other sciences learned long ago to work in groups: large collaborations, shared instruments, credit for each role. Mathematics is learning it now, and proof assistants are the reason it can:
- In **2009**, the Polymath projects showed that open, many-handed work on research problems is possible.
- From **December 2020 to July 2022**, the **Liquid Tensor Experiment** answered a challenge by Peter Scholze. A team led by Johan Commelin verified in Lean the central theorem of his work with Dustin Clausen. Scholze said the experiment changed his view of what proof assistants can do.
- In **September 2024**, Terence Tao launched the **Equational Theories Project**. Many contributors, together with computers, determined all 22,028,942 implications between 4,694 simple equational laws of magmas, with the proofs and refutations formalised in Lean.
- The formalisation of **Fermat's Last Theorem** in Lean, led by Kevin Buzzard, is building one of the deepest proofs of the last century in public, piece by piece.

These projects share three things:
- a **checker** that removes the need to trust each contributor;
- a **map** of what is done and what is left (their "blueprints");
- **small units of work** that a person can own.

Our game makes these three things the centre of play, and opens them to anyone. In that sense it is meant as real infrastructure for the change already happening: mathematicians working as groups, like other scientists, without giving up rigour.

### 9. Human labour and the means of production

Whenever the tools of production change, the question is who the tools serve. Proof assistants and AI systems are new means of production for mathematics. They can concentrate credit in the hands of those who own the machines, or they can spread the ability to contribute to anyone who can think.

Our position:
- **Human labour stays the highest value in this game.** The machine checks, and it may also propose. The understanding, the explanation, the choice of what matters and the care for those who learn are human work, and the game credits them by name.
- **Peace with the machines.** Machine-made routes are welcome; they will be credited to the tool and to the person who ran it, on a board of their own (planned). They are never mixed with human routes, and never hidden.
- **The old questions return.** How our tools change our relations to each other, to credit and to work has been asked for generations, and it must be asked again here. A game cannot answer it, but it can refuse to hide it.

We want to make science *with* AI, at peace with it, and without letting it erase the people who do the thinking.

### 10. Why do mathematics at all?

In 2026 Terence Tao asked every mathematician to face this question openly: in his talk "Mathematics in the Age of AI" at the International Congress of Mathematicians, and in his essays "The Future of Mathematics" and "Mathematics has changed. Let's act like it".
- If machines can solve problems, what is mathematics for?
- His answer leans on William Thurston, who wrote in *On Proof and Progress in Mathematics* (1994) that mathematics is about human understanding. Tao suggests stressing the word *human*.
- He also asks the community to set its own rules for the use of AI, instead of leaving them to others.

We owe our own answer, and we give it in three places:
- **In this text.** We do mathematics to understand, together, and to pass that understanding on without asking anyone to trust us. Proofs are how understanding is made public and permanent; the kernel is how it is made checkable by anyone; play is how it is passed on.
- **In the rules of the game.** The game credits understanding, not only results:
  - the informal explanation of a place;
  - the explanation of a method;
  - the audit of a statement;
  - the lesson that brings a student from a definition to a theorem.

  A machine-made route will earn its mark on its own board; the human who explains why it works will earn another (planned).
- **In every player** (planned; the demo has no accounts). The first question a member will be asked is not a form but this: *why do you do mathematics?* The answer is theirs. It will be kept with their profile, can stay private or be shown, and can be changed at any time. A community that has to answer the question out loud will set its own rules for AI, as Tao asks.

### 11. Not the only game

Playable mathematics did not start with us, and it must not end with us.
- Kevin Buzzard's **Natural Number Game** taught a generation of students to prove theorems in Lean by playing.
- The **Lean game server** (lean4game, developed at Heinrich Heine University Düsseldorf from the Natural Number Game) hosts games written by others, and anyone can write one.
- Many games teach geometric construction, algebra or logic without a proof checker.

Our game is meant as a **world**, not a walled garden:
- **Other games can join it** (planned). A level that proves a statement in Lean can be bound to the place it proves, and become an encounter there, credited to its authors, with a link back to the original game.
- **The encounter format is meant to be open** (planned). Anyone will be able to write encounters for any place.
- **The data is meant to be open** (once the licences are settled with the community). The map, the ranks and the measurements are made to be used by anyone who wants to build a different game on the same mathematics.

There should be many ways to play mathematics, as there are many ways to do it. What they should share is the judge and the map.

---

## Part II: The judge and the army

### 12. Principles of the Army of Truth

1. **Truth has one arbiter.** A statement counts as proved in our world when, and only when, the Lean kernel accepts a proof of it from the three axioms every reader can see: propositional extensionality, quotient soundness and choice. No authority, vote, reputation or payment changes that.
2. **An army, not a hierarchy.** Anyone may join, anyone may check, and anyone's correct contribution counts the same.
3. **Credit is exact.** Every place on the map will carry its author, its route and its date (planned; today a place card names its source file).
4. **What is not yet true is honest fog.** Conjectures, gaps and unfinished proofs are drawn as fog or scaffolding, never as land.
5. **Extensions are decided together.** Anything that would let the game accept more than the kernel proves goes to the community first.
6. **Measurements are not mathematics.** We measure how a library is built, and we say so whenever we draw an analogy.
7. **An AI suggestion is only a suggestion.** It never counts as a counterpart of a claim, a place or a result until Lean has passed it.

### 13. The speedrunners

For more than a decade, a small community has been running Half-Life (Valve, 1998) as fast as it can. The public leaderboard on speedrun.com shows:
- In the category for the original release (WON), the first verified run dates from April 2014, at 34 minutes 29 seconds.
- Twelve years later, in October 2026, the record fell below 24 minutes for the first time: 23:58.973.
- In the category for the Steam version, the earliest verified run (2016) took 46:28; the record stands at 26:30.174.

Nobody needs a faster run of a game from 1998. They do it anyway, and they lower it by seconds.

What they do is close to what we do:
- **They play inside a fixed formal system.** The game's code does not change. Every technique they use was already implied by it, waiting to be found.
- **Their techniques are theorems about the engine.**
  - *Bunny hopping* came from Quake and carried over to Half-Life's engine. In that engine family the speed limit applies to the velocity's projection on the wished direction, not to the total speed, so steering at the right angle while airborne gains speed.
  - The *gauss boost* turns the recoil of a charged weapon into motion.
  - Some techniques carry the name of the person who found them, as theorems do.
  - Each was found, then explained, then refined.
- **They have well-posed open problems.** The chapter *Blast Pit* ends with a long detour: the player travels through tunnels to switch on power and fuel at two separate places, and only then can fire the engine that kills the tentacle creatures. In his video *Half-Life Oddities: Blast Pit* (from 24:17), the speedrunner Jeepy shows that the only thing between the player and the fire button is a small invisible volume, which is switched off if a player gets inside it. Nobody has found a legitimate way into it. If someone does, without breaking the rules, the whole route changes overnight. This is an open problem in the full sense:
  - it is stated precisely;
  - everyone knows what a solution would mean;
  - the rules for an acceptable solution are fixed in advance;
  - a solution would reorganise everything that depends on it.

  Mathematics has conjectures of exactly this shape, and the game draws them the same way: a target in the fog, with the realm that would change already mapped.
- **Understanding why is indispensable.** A runner who knows the vector arithmetic knows the optimal angle and the limits; one who only copies the motion stalls. At the level of seconds, the explanation is what lets the record fall again. This is the difference between knowing a result and understanding its proof.
- **The line between exploiting and cheating is drawn by rules.**
  - Anything the unmodified game allows is fair; modifying the game is not.
  - Categories separate versions and agreed rule sets.
  - Records count only with evidence anyone can check.
  - The community has struck runs from the board when the evidence did not hold.
- **The reward is the understanding itself.** Small groups, a tiny world, hard and shared facts, the pleasure of knowing why. That is how much of pure mathematics has always lived.

The correspondence:

| Speedrunning | Playing mathematics |
|---|---|
| the unmodified game code | the kernel and the library's definitions |
| a run, with video as evidence | a route (a proof), with the kernel as evidence: stronger, because anyone re-checks it mechanically |
| the time | the route rank (lower is better), the term size, the methods used |
| a new technique and its explanation | a new lemma or method, with its informal explanation |
| categories | axiom sets and method classes (classical or constructive, no compiled shortcuts) |
| cheating | `sorry`, extra axioms, a changed statement: never land |
| tool-assisted runs, on their own board | machine-made routes, on their own board |

What this means for mathematicians in a new era:
- **Contribution in small, verifiable units.** A shorter route, a removed gap, an audited statement or a bridge between two fields is credited the moment the kernel accepts it, with the author's name on the map.
- **Niche is a home, not a weakness.** A small group devoted to a narrow world can do deep, cumulative, rigorous work for decades. Every niche gets its district, its board and its records.
- **Understanding is the human part.** As machines produce more proofs, the explanation that turns a proof into a technique others can use becomes the most valuable thing a person contributes.

We say **verified work**, not "proof of work": that phrase belongs to cryptography, and "proof" belongs to mathematics.

### 14. Beyond mathematics

Can the same system serve other sciences? Partly, and the limits are instructive:
- **Wherever a field has derivations, the method carries over.** Theoretical physics, the theory of computation, economics in its formal parts, logic, linguistics with formal grammars. Statements, proofs, a checker, a map of what stands on what, honest fog: all of it applies as it stands. Formal libraries for physics are already being written.
- **Where a field rests on observation, the kernel judges only the reasoning, not the world.** A map of an experimental science would have two kinds of land:
  - *derived*, checked by a kernel;
  - *observed*, resting on data, instruments and replication.

  The second needs other checkers: open data, provenance, independent replication. The game's structure still applies (what stands on what, who did what, what is assumed), but its judge is no longer one kernel.
- **Every science could use the trust ledger.** Every result could say what it assumes and on whose work it stands.

We start with mathematics because only there is the judge perfect. The rest is an open question we would like to work on with people from those sciences.

---

## Part III: The system

### 15. The world as an order

We take a formal library, Mathlib, and turn it into a world.
- **Places.** Every definition, lemma and theorem a person would recognise is a *place*. Machine-generated plumbing (instances, auxiliary names, structure projections) is folded away. Logic and Lean's core types form the *bedrock* underneath.
- **Roads.** A road from A to B means A *stands on* B: A's statement or proof uses B directly, through any plumbing in between.
- **The order.** The places with "stands on" form a finite partial order, after the rare cycles are cut where they are met.

From the order we compute:
- **Rank,** the height of a place: the length of the longest chain of places below it. This is exactly the height of an element in a partially ordered set.
- **Realms.** A finite order is a finite topological space (the Alexandrov topology, whose open sets are the down-closed sets). A place's *realm*, everything it stands on, is exactly its smallest open neighbourhood. Entering a realm restricts the world to an open subspace; going back undoes it. Every realm is again a finite space of the same kind, which is why zooming feels fractal.
- **Topology of a realm.**
  - Below a single theorem the order complex is a cone, so it is contractible: no interesting topology there.
  - The interesting topology lies in the *proper part* (everything strictly below) and in the Hasse diagram.
  - We compute the Möbius number μ, the reduced Euler characteristic of the proper part (by Hall's theorem), and the first Betti number of the Hasse graph. That Betti number counts how often a realm reaches the same lemma by different paths inside one proof. It is not the number of different proofs.
- **Routes.** Different proofs of the same statement are different *routes*, ranked by how low they stand. A new route lower than every known one is a visible achievement.
- **Bedrock and axioms.** Below the lowest places lie Lean's logic, its core types and the three axioms. Their order is real too: an axiom's own statement needs equality to be stated, so it does not sit at the absolute floor.
- **Trust.** Every place carries its ledger:
  - the kernel's acceptance; re-checked with Lean's bundled checker where recorded (today only our own encounter modules; the same kernel implementation, so not yet an independent check);
  - the axioms it uses;
  - whether it rests on an unfinished proof (`sorry`) or on an extra assumption.

  What stands on an assumption is drawn as scaffolding, labelled with what it assumes, and turns into land when the assumption is proved.

Everything is computed by programs in the open, from the library's own data. A picture is never evidence: every visual property encodes one fact or is pure geometry, and the rule is published.

### 16. What the map told us

Measured on Mathlib at commit fc4f59e for Lean 4.36.0 (21–22 November 2026; measured again on 28 November 2026 with rank rule v2, under which Mathlib's own lemmas about lists, options and characters count as places, `rank/RULES.md`):
- **Size.** 807,193 declarations, of which 295,010 are places, connected by 34,449,362 roads.
- **Heights.**
  - The intermediate value theorem stands at rank 39.
  - Quadratic reciprocity stands at 154.
  - The irrationality of √2 stands at 93.
  - The fundamental theorem of algebra stands at 220.
  - The highest place stands at 263.
- **Shape.**
  - As an undirected network Mathlib is an extreme small world: most places are within two steps of each other (the diameter is about 9), and box counting could not fit a fractal dimension.
  - As an order it has an effective dimension of about 1.9, estimated in two ways, on the same order, borrowed from the study of causal sets in physics (a reading, not a theorem):
    - the growth of what a result stands on (exponent 1.90, 95 % interval 1.88–1.91);
    - the fraction of related pairs in random intervals (median 1.85).
  - The dimension drifts with scale. The library is not a uniform space.
- **The Langlands programme.** The programme connects Galois representations, automorphic forms and L-functions. In Mathlib only one of these three edges is built: L-functions to modular forms, with 490 places standing on both. The Galois-to-automorphic edges have no bridge yet.
- **The Lean formalisation of Fermat's Last Theorem** (measured at its commit of 18 November 2026, with rank rule v1) is building that missing edge:
  - it holds "this Galois representation is automorphic of level N" as a definition, with theorems on top;
  - 49 places rest directly on an unfinished step or on an axiom that stands for results known in the 1980s, and 113 places stand on those;
  - its automorphic forms live on quaternion algebras and do not yet touch Mathlib's classical modular forms. Connecting the two is a real target.
- **The Cantor set.** The Hausdorff dimension of the Cantor set, log 2 / log 3, has been known since 1918. Mathlib has the Cantor set and Hausdorff dimension, but not this theorem. It is fog: not unproved, just unwritten.

None of these is a theorem about mathematics. They are facts about the state of our shared, checkable knowledge, the state a community needs to see in order to act.

We thank the authors of Mathlib and the team of the FLT project, led by Kevin Buzzard. Their work in the open is what made these measurements possible, and every number above describes their effort.

### 17. Playing

- **Encounters.** A proof is a game. In Hintikka's game semantics, "for every ε there is a δ" is a duel: one player picks ε, the other answers with δ, and the first looks for an x that breaks the claim. Our first encounters are such duels, played with exact rational numbers. Each ends in a certificate the kernel has already checked.
- **Routes** are new proofs of known statements, ranked.
- **Raids** are group efforts on a target:
  - *formalisation*: remove the gaps of a known proof;
  - *audit*: check a claimed proof, and check that its statement really is the one it claims, for example Mathlib's own `RiemannHypothesis`, not a look-alike;
  - *bridge*: connect two fields;
  - *research*: map the fog around an open statement.
- **Doors are open.** Every place has an address. Anyone can read, walk down to the axioms and play. An account will be needed only to own something: credit, notes, a claimed quest (planned; the demo has no accounts).

### 18. What it can give back

A game earns its place in mathematics only if mathematicians get something from it that they could not easily get otherwise. We list what we think is real, and we mark what is still only a question.

**What it offers now:**
- **An axiom profile of a whole library.** For every place we compute the axioms its proof uses, all the way down. That yields a map of what is choice-free, and of what rests on `native_decide` or on an unfinished step. The map shows *usage*, not *need*: Mathlib uses classical logic freely, often only to decide a proposition. The gap between what a proof happens to use and what a theorem needs is a research question in its own right.
- **Constructive routes, credited one by one** (planned). A new proof of a theorem that avoids the axiom of choice is a route in its own category, checked by the kernel and credited to its author. Each is a small, genuine contribution to constructive mathematics. Where a theorem must be reformulated to become constructive, the reformulation is audited, so nobody proves a weaker statement under the old name.
- **Strength labels from the literature.** Reverse mathematics (Friedman, Simpson) classifies theorems by the axioms they need. Over a weak base theory, for example:
  - the intermediate value theorem is provable in the base theory itself;
  - the Heine–Borel covering lemma for [0, 1] is equivalent to weak König's lemma;
  - the Bolzano–Weierstrass theorem is equivalent to arithmetical comprehension.

  We propose to attach these known classifications to the formal statements, each with its citation and an auditor's name. We would like to hear of existing links of this kind.
- **Necessary hypotheses and a counterexample zoo.** Showing that a hypothesis cannot be dropped, by a counterexample, or that it can be weakened, is credited work. The counterexamples are collected next to the theorems they guard, a resource for teaching and research alike. Mathlib already keeps a folder of counterexamples, and this gives it a map and a community.

**What it can help answer:**
- **A machine-checked table of reverse mathematics.** The programme's results could become a table of small facts, each checked by a machine and each with an author, as the Equational Theories Project did for laws of algebra. It needs experts to formalise the base theory and the coding of analysis in it. The game can be their notebook, their map and their board, and it does not replace them.
- **Does height in a library follow logical strength?** With strength labels, one can test whether theorems that need more axioms stand higher in the order. Either answer would tell us something about how we build mathematics.
- **More elementary, relative to a library.** A route at a lower rank uses fewer layers of the library. That is a formal shadow of the old value of elementary proofs, and it must always be stated relative to a library and a version.
- Later, with specialists: proof mining (Kohlenbach), which extracts explicit bounds from classical proofs, as raids on chosen theorems.

**What we do not offer.** Measurements of the library's shape, such as the topology of a realm, are true facts about the library. We do not yet know what they say about mathematics, and we will not suggest more than we know.

**What the game is.** MathRPG is a laboratory of thought that tests abstract claims about mathematics against the formal record:
- the Lean kernel decides what is proved;
- measurements say in which precise senses a claim holds;
- the game marks openly which words remain interpretation.

The claims it tests are about formal libraries of mathematics, not about mathematics itself. We think this dependence is in the nature of the work, not a defect:
- **A shared record.** Before formal libraries there was no shared, checkable record of mathematical objects, and so no firm ground for any view of how they exist outside us. A library compressed into a small checking core is such a record, and it is the first thing we can interpret with numbers instead of impressions.
- **A natural limit.** The laboratory's limits are formal too, and that is a natural limit: what a formal system cannot say about itself, the laboratory cannot say either.
- **What stays outside it.** Why people define objects the way they do. People can always explain one theory through many different toy models, and they always could. Two definitions that say the same thing in different words turn the question into a search for a map between them. Choosing a name before a definition is already a compression, and mathematicians follow a certain taste for definitions, much as bees follow a scent. The laboratory measures where such choices lead; why we make them stays a reading, and we label it so.

### 19. What we do not claim

- We do not prove anything. The kernel does, or nothing does.
- We do not decide which statements matter; communities do.
- A beautiful picture is not evidence.
- Measurements describe a library at a date and a version, and we state both.
- The analogies (spacetime, fractals, speedruns, theology) are analogies.

### 20. An invitation

This text is addressed first to mathematicians and to everyone who studies mathematics today; the door is open to all.
- If you are a student, enter at any address and walk down to the axioms.
- If you are a mathematician, bring a route, an audit, or a paper with its statements tagged, and watch it become land.
- If you have claimed a proof, bring the code: the kernel will hear it in public.
- If you only want to watch, watch: every proved place on the map was checked by Lean's kernel, and anyone with Lean can check it again.
