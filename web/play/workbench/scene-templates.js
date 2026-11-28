// Ready-made argument scenes for the workbench (mathrpg-scene/1, kind "argument"; docs/specs/scene-1.md).
// Every template passes the provider's validator (video/render.py validate_argument); world/test_play.py checks
// that, so a template here always renders with Manim. Pick one, then change its steps.
//
// Rules the validator keeps: the first step writes; "replace" swaps one top-level fragment of the previous
// expression ("from" occurs exactly once, and the result must equal "tex"); "highlight" and "pause" keep the
// previous expression; a term never sits inside braces.

const w = (tex, caption = "") => ({ tex, caption, transform: { kind: "write" } });
const r = (tex, from, to, caption = "") => ({ tex, caption, transform: { kind: "replace", from, to } });
const h = (tex, term, caption = "") => ({ tex, caption, transform: { kind: "highlight", term } });
const p = (tex, caption = "") => ({ tex, caption, transform: { kind: "pause" } });

export const templates = Object.freeze([
  { id: "adding-one", group: "Basics", title: "Adding one", steps: [
    w("x+1", "Start here."),
    r("x+2", "1", "2", "Change the constant."),
    h("x+2", "2", "Read the result."),
  ] },
  { id: "equation-steps", group: "Basics", title: "Solving a linear equation", steps: [
    w("3x + 5 = 20", "Solve for x."),
    w("3x = 15", "Subtract 5 from both sides."),
    w("x = 5", "Divide both sides by 3."),
    h("x = 5", "5", "Check: 3 · 5 + 5 = 20."),
  ] },
  { id: "binomial-square", group: "Algebra", title: "Square of a sum", steps: [
    w("(a+b)^2", "Square a sum."),
    w("(a+b)(a+b)", "A square is a product with itself."),
    w("a^2 + ab + ba + b^2", "Multiply every term by every term."),
    r("a^2 + 2ab + b^2", "ab + ba", "2ab", "ab and ba are equal."),
    h("a^2 + 2ab + b^2", "2ab", "The middle term is twice the product."),
  ] },
  { id: "difference-of-squares", group: "Algebra", title: "Difference of squares", steps: [
    w("(a-b)(a+b)", "A difference times a sum."),
    w("a^2 + ab - ba - b^2", "Multiply out."),
    h("a^2 + ab - ba - b^2", "ab - ba", "The middle terms cancel."),
    w("a^2 - b^2", "What is left."),
  ] },
  { id: "completing-square", group: "Algebra", title: "Completing the square", steps: [
    w("x^2 + 6x + 5 = 0", "Solve a quadratic equation."),
    r("x^2 + 6x + 9 - 4 = 0", "5", "9 - 4", "Write 5 as 9 − 4."),
    r("(x+3)^2 - 4 = 0", "x^2 + 6x + 9", "(x+3)^2", "The first three terms are a perfect square."),
    w("(x+3)^2 = 4", "Move 4 to the other side."),
    w("x + 3 = \\pm 2", "Take square roots."),
    w("x = -1 \\quad \\text{or} \\quad x = -5", "Two solutions."),
  ] },
  { id: "quadratic-formula", group: "Algebra", title: "The quadratic formula", steps: [
    w("ax^2 + bx + c = 0 \\quad (a \\neq 0)", "A general quadratic equation."),
    w("x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}", "Its roots."),
    w("\\Delta = b^2 - 4ac", "The discriminant."),
    h("\\Delta = b^2 - 4ac", "\\Delta", "Δ > 0: two real roots; Δ = 0: one; Δ < 0: none."),
  ] },
  { id: "gauss-sum", group: "Sums and series", title: "The sum 1 + 2 + … + n", steps: [
    w("S = 1 + 2 + \\cdots + n", "Add the first n numbers."),
    w("S = n + (n-1) + \\cdots + 1", "Write the sum backwards."),
    w("2S = (n+1) + (n+1) + \\cdots + (n+1)", "Add the two lines term by term."),
    r("2S = n(n+1)", "(n+1) + (n+1) + \\cdots + (n+1)", "n(n+1)", "There are n equal terms."),
    w("S = \\frac{n(n+1)}{2}", "Divide by 2."),
    h("S = \\frac{n(n+1)}{2}", "\\frac{n(n+1)}{2}", "Gauss's formula."),
  ] },
  { id: "geometric-series", group: "Sums and series", title: "A finite geometric series", steps: [
    w("S = 1 + r + r^2 + \\cdots + r^{n-1}", "Powers of r."),
    w("rS = r + r^2 + \\cdots + r^{n}", "Multiply by r."),
    w("S - rS = 1 - r^{n}", "Subtract: everything else cancels."),
    r("(1-r)S = 1 - r^{n}", "S - rS", "(1-r)S", "Factor out S."),
    w("S = \\frac{1 - r^{n}}{1 - r} \\quad (r \\neq 1)", "Divide by 1 − r."),
  ] },
  { id: "telescoping", group: "Sums and series", title: "A telescoping sum", steps: [
    w("\\sum_{k=1}^{n} \\left(\\frac{1}{k} - \\frac{1}{k+1}\\right)", "Differences of neighbours."),
    w("\\left(1 - \\frac{1}{2}\\right) + \\left(\\frac{1}{2} - \\frac{1}{3}\\right) + \\cdots + \\left(\\frac{1}{n} - \\frac{1}{n+1}\\right)", "Write it out."),
    w("1 - \\frac{1}{n+1}", "Each middle term cancels with the next."),
    w("\\lim_{n \\to \\infty} \\left(1 - \\frac{1}{n+1}\\right) = 1", "The infinite sum is 1."),
  ] },
  { id: "induction-odd", group: "Proof patterns", title: "Induction: odd numbers add up to squares", steps: [
    w("1 + 3 + \\cdots + (2n-1) = n^2", "Claim for every n ≥ 1."),
    w("n = 1: \\quad 1 = 1^2", "Base case."),
    w("1 + 3 + \\cdots + (2n-1) + (2n+1)", "Step: add the next odd number."),
    r("n^2 + (2n+1)", "1 + 3 + \\cdots + (2n-1)", "n^2", "Use the claim for n."),
    w("n^2 + 2n + 1 = (n+1)^2", "This is the claim for n + 1."),
  ] },
  { id: "contradiction", group: "Proof patterns", title: "Proof by contradiction", steps: [
    w("\\text{Assume } \\neg P", "Suppose the statement is false."),
    p("\\text{Assume } \\neg P", "Reason from the assumption…"),
    w("Q \\land \\neg Q", "…until something and its opposite both hold."),
    w("\\therefore P", "So the assumption was wrong."),
  ] },
  { id: "sqrt-two", group: "Proof patterns", title: "√2 is irrational", steps: [
    w("\\sqrt{2} = \\frac{p}{q}", "Suppose √2 is a fraction in lowest terms."),
    w("2q^2 = p^2", "Square and multiply by q²."),
    w("p = 2k", "p² is even, so p is even."),
    w("2q^2 = 4k^2", "Substitute."),
    w("q^2 = 2k^2", "So q is even too."),
    w("2 \\mid p \\;\\land\\; 2 \\mid q", "Both are even: not lowest terms. A contradiction."),
  ] },
  { id: "euclid-primes", group: "Proof patterns", title: "There are infinitely many primes", steps: [
    w("p_1, p_2, \\ldots, p_n", "Suppose these are all the primes."),
    w("N = p_1 p_2 \\cdots p_n + 1", "Multiply them and add 1."),
    h("N = p_1 p_2 \\cdots p_n + 1", "+ 1", "Each p_i leaves remainder 1 when dividing N."),
    w("p \\mid N, \\quad p \\notin \\{p_1, \\ldots, p_n\\}", "A prime factor of N is a new prime."),
  ] },
  { id: "epsilon-delta", group: "Analysis", title: "ε–δ: squaring is continuous at 2", steps: [
    w("|x^2 - 4| = |x-2| \\, |x+2|", "Factor."),
    w("|x-2| < 1 \\Rightarrow |x+2| < 5", "Stay within 1 of 2."),
    w("|x^2 - 4| < 5 \\, |x-2|", "So the gap is at most five times the distance."),
    w("\\delta = \\min(1, \\tfrac{\\varepsilon}{5})", "Choose δ."),
    w("|x-2| < \\delta \\Rightarrow |x^2 - 4| < \\varepsilon", "The Prover wins every play."),
  ] },
  { id: "derivative-square", group: "Analysis", title: "The derivative of x²", steps: [
    w("\\frac{(x+h)^2 - x^2}{h}", "The difference quotient."),
    w("\\frac{x^2 + 2xh + h^2 - x^2}{h}", "Expand."),
    w("\\frac{2xh + h^2}{h}", "Cancel x²."),
    w("2x + h", "Divide by h, for h ≠ 0."),
    w("\\lim_{h \\to 0} (2x + h) = 2x", "Let h go to 0."),
  ] },
  { id: "chain-rule", group: "Analysis", title: "The chain rule", steps: [
    w("(f \\circ g)'(x) = f'(g(x)) \\cdot g'(x)", "Outer derivative times inner derivative."),
    w("\\frac{d}{dx} \\sin(x^2)", "An example."),
    w("\\frac{d}{dx} \\sin(x^2) = \\cos(x^2) \\cdot 2x", "Outer: cos; inner: 2x."),
  ] },
  { id: "integral-x2", group: "Analysis", title: "The area under x²", steps: [
    w("\\int_0^1 x^2 \\, dx", "The area under x² from 0 to 1."),
    w("\\left[ \\frac{x^3}{3} \\right]_0^1", "Use an antiderivative."),
    w("\\frac{1}{3} - 0", "Evaluate at the ends."),
    r("\\frac{1}{3}", "\\frac{1}{3} - 0", "\\frac{1}{3}", "The area is one third."),
  ] },
  { id: "am-gm", group: "Inequalities", title: "Arithmetic and geometric mean", steps: [
    w("(\\sqrt{a} - \\sqrt{b})^2 \\geq 0", "A square is never negative."),
    w("a - 2\\sqrt{ab} + b \\geq 0", "Expand."),
    w("\\frac{a+b}{2} \\geq \\sqrt{ab}", "Rearrange: AM ≥ GM."),
    h("\\frac{a+b}{2} \\geq \\sqrt{ab}", "\\geq", "Equality exactly when a = b."),
  ] },
  { id: "triangle-inequality", group: "Inequalities", title: "The triangle inequality", steps: [
    w("|a + b| \\leq |a| + |b|", "A side is never longer than the other two together."),
    w("-|a| \\leq a \\leq |a|, \\quad -|b| \\leq b \\leq |b|", "Bounds for each number."),
    w("-(|a| + |b|) \\leq a + b \\leq |a| + |b|", "Add them."),
    w("|a + b| \\leq |a| + |b|", "This is the claim."),
  ] },
  { id: "euler-identity", group: "Complex numbers", title: "Euler's identity", steps: [
    w("e^{i\\theta} = \\cos\\theta + i\\sin\\theta", "Euler's formula."),
    w("e^{i\\pi} = \\cos\\pi + i\\sin\\pi", "Put θ = π."),
    w("e^{i\\pi} = -1 + 0", "cos π = −1 and sin π = 0."),
    w("e^{i\\pi} + 1 = 0", "Five constants in one line."),
  ] },
  { id: "de-morgan", group: "Sets and logic", title: "De Morgan's laws", steps: [
    w("\\overline{A \\cup B} = \\overline{A} \\cap \\overline{B}", "Not in A or B means in neither."),
    w("\\overline{A \\cap B} = \\overline{A} \\cup \\overline{B}", "Not in both means missing from one."),
    w("\\neg (P \\lor Q) \\iff \\neg P \\land \\neg Q", "The same law for statements."),
  ] },
  { id: "pythagoras", group: "Geometry", title: "Pythagoras", steps: [
    w("a^2 + b^2 = c^2", "Legs a and b, hypotenuse c."),
    w("3^2 + 4^2 = 5^2", "An example."),
    w("9 + 16 = 25", "Check it."),
    h("9 + 16 = 25", "25", "It holds."),
  ] },
]);
