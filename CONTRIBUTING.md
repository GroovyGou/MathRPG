# Contributing

MathRPG is an experimental proposal to the Lean community, not a release (`docs/proposal-lean-community.md`). The most
useful contribution now is an opinion on the questions in that proposal.

## Opinions and questions

- Use **Discussions** for opinions, questions and ideas.
- Use **Issues** for something that does not work: what you did, what you expected, what happened, your browser or
  operating system. A screenshot helps.

## Changes

1. Read `AGENTS.md`: it lists the folders, the tests and the rules for changes.
2. Keep a change small and run the tests before you open a pull request (see "Tests" in `README.md`). A skipped test
   is not a failure; a failing one is.
3. Data in `topology/`, `rank/`, `worlds/`, `scenes/` and `landmarks/` is generated: change the tool that makes it,
   not the file.
4. What is proved is decided by Lean's kernel. A change must not make the game claim more than Lean checked.

The licences are drafts (`LICENSE`, `LICENSE-CC-BY`, `NOTICE`). By sending a contribution you agree that it is
published under the licence of the files it changes.

## Security

Please do not report vulnerabilities in public: see `SECURITY.md`.
