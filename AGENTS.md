# Repository development rules
- Develop on feature branches and merge into `master` through GitHub pull requests.

- Work each new major tool feautre must be on it's own branch named feature/<tool_feature_name>. Before starting 
any work, verify the branch exists both locally and on the remote. If the branch
does not exist in both locations, prompt the user on if you should create the branches
and don't proceed until they provide an answer.

- Never commit runtime databases or credentials.

- Keep a project_log.md file. This file tracks changes, trades, and design
decision in a way that the project's development over time can be understood.

- Keep `architecture.md` up to date with every repository update. Record which
  features are implemented, how they fit together, and any changes to shared
  components, interfaces, or data flow.

# Repository workflow

- Before starting a new feature, review `architecture.md` and assess how the
  proposed design fits the existing KiCad toolset. Identify capabilities the
  feature can reuse and recommend any design changes that would improve
  compatibility or avoid duplicate implementations before starting work.

- Consult `kicad_issues.md` before working on a KiCad integration. Record new
  KiCad issues there as they occur, including the affected version, symptom,
  confirmed cause when known, and the verified fix or workaround.

- Before completing a task, launch kicad and verify the feature works.

- Open a pull request, including a draft, only when the user explicitly asks
  for one. Continue iterating, committing, and pushing on the feature branch
  while awaiting that request. When requested, open a draft against `master`
  by default and include a summary and the test results in the description.

- Before merging, run unit and functional tests and verify that the project's
  `project_log.md` is up to date. Merge through GitHub after the pull request is
  ready for review and all required CI checks pass.

- Commit each completed task and push it to the configured GitHub remote
`origin`. Keep unrelated work out of the commit.

