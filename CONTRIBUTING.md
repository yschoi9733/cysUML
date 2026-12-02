# Contributing to cysUML

Bug reports, feature requests and pull requests are all welcome.

## Language

Write issues, pull requests and commit messages in English or Korean. Code comments may be in English too, and we
won't translate them. The comments already in the code are in Korean.

## Reporting a problem with a drawing

cysUML draws exactly the input it is given, so we need that input to reproduce a problem. Please include:

- The input file, `<file_name>.cysuml.json`. cysUML saves it next to the PNG whenever it draws, and the tool's result
  gives the paths of both (by default they are under `diagrams/` in the folder the server runs in). Paste its contents
  into the issue. If the tool returned an error instead of a drawing, the file may be missing or left from an earlier
  drawing: paste the arguments your assistant passed to the tool instead (MCP clients usually let you expand a tool call
  to see them).
- The PNG, if one was drawn.
- The text the tool returned: the check result, or the error.
- Your cysUML version. If you pinned a version number (`uvx cysuml@<version>`), it is that one. If you run it from a
  git URL or a working copy, say so, with the commit if you know it. Otherwise this prints the version uvx starts now:

  ```
  uvx --from cysuml python -c "from importlib.metadata import version; print(version('cysuml'))"
  ```

  Your client may still be running an older version it started earlier, so restart the client and check that the
  problem is still there.

- Your MCP client (Claude Code, Claude Desktop, Cursor, …) and operating system.

The "Bug report" issue form asks for each of these.

## Pull requests

- For anything more than a small fix, open an issue first so we can agree on the approach before you write the code.
- Branch from `main`. If the pull request resolves an issue, make the first line of its description
  `Closes #<number>`.
- Pull requests are squash-merged, so the pull request title becomes the commit message on `main`. Start it with a
  type such as `feat`, `fix`, `refactor`, `docs` or `chore`, as in `docs: fix a typo in the README`. If
  you leave the type out, it is added before merging.
- Drawings use only the fonts bundled in `src/cysuml/fonts/`. Don't load fonts from the operating system's font
  folders: the same input would then draw differently on different machines.
- [README.ko.md](README.ko.md) is the Korean version of the README. If you change `README.md` and can't update
  `README.ko.md`, say so in the pull request and we'll do it.
- Run the tests before you open the pull request. How to set up, run the tests, and try your working copy in an MCP
  client is in the [Develop](README.md#develop) section of the README.
- If you change dependencies or `requires-python` in `pyproject.toml`, run `uv lock` and commit the updated `uv.lock`
  too. CI fails if the two files don't match.

## License

By contributing, you agree that your contribution is licensed under the [MIT License](LICENSE), like the rest of
cysUML.
