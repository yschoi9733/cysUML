# cysUML

[![yschoi9733/cysUML MCP server](https://glama.ai/mcp/servers/yschoi9733/cysUML/badges/score.svg)](https://glama.ai/mcp/servers/yschoi9733/cysUML)
[![test](https://github.com/yschoi9733/cysUML/actions/workflows/test.yml/badge.svg?branch=main&event=push)](https://github.com/yschoi9733/cysUML/actions/workflows/test.yml?query=branch%3Amain+event%3Apush)

<!-- mcp-name: io.github.yschoi9733/cysuml -->

An MCP server for document-ready UML diagrams: the AI lays them out, cysUML draws and checks them.

[한국어 안내](https://github.com/yschoi9733/cysUML/blob/main/README.ko.md)

Auto-layout tools keep boxes apart, but they decide where everything goes, so it is hard to get the arrangement you
want; with PlantUML, labels can also land on arrowheads and lines (see the picture below). cysUML takes the other way
round: your AI assistant decides where every box goes, cysUML draws exactly that and checks the drawing. An assistant
placing boxes itself can get it wrong, so if boxes overlap, a line runs through a box or a label, or labels overlap,
the check fails and says what to move. The assistant fixes the layout and draws again until the check passes.

- Several kinds of UML diagram; the list is under [Use](#use). Sequence diagrams are laid out by cysUML from the order
  of participants and messages, and checked the same way.
- PNG output. The fonts are bundled, so every machine draws the same picture, Korean text included.

The picture below draws one model, 10 classes and 9 relations, with PlantUML, Mermaid and cysUML. PlantUML and Mermaid
got no layout hints, and the counts and marks hold for this one model;
[scripts/compare_images.py](https://github.com/yschoi9733/cysUML/blob/main/scripts/compare_images.py) redraws it.

![The same 10-class model drawn three ways: PlantUML, where 8 of the 10 multiplicities touch an arrowhead or a line; Mermaid, whose multiplicities stay clear but whose inheritance triangles stop short of Payment; and cysUML, placed by the assistant in one draw and passing the check](https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/vs-auto-layout.png)

For example, in the pictures that follow, the assistant first put Product right under OrderLine, on the line from
Customer to Payment. The line then passes under the Product box, which hides it, and the picture says something the
model doesn't: Product is not related to Customer or Payment, yet it looks as if `pays` joined Customer to Product,
and as if Product had its own line to Payment. The check fails on exactly this and tells the assistant to move that
box or change the line's bend points:

> A line passes through a box: line Customer->Payment (relations[3]), box Product (190, 240, 130×93). Move that box, or fix the bend points (via) so the line goes around it.

![First try, which fails the check: the line from Customer to Payment is hidden under the Product box, so pays looks like a relation between Customer and Product, and Product seems to have its own line to Payment](https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/first-try.png)

The assistant moved Product to the right of OrderLine, pulled Payment and CardPayment left into the room it left,
drew again, and the check passed:

![Fixed layout, which passes the check: Product sits to the right of OrderLine, and the line from Customer to Payment runs clear](https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/fixed.png)

## Install

You need [uv](https://docs.astral.sh/uv/). This one line downloads cysUML from [PyPI](https://pypi.org/project/cysuml/)
and starts the server:

```
uvx cysuml
```

It talks MCP over stdin/stdout, so on its own it just waits for a client. Register it with your MCP client instead.

**Claude Code**

```
claude mcp add cysuml -- uvx cysuml
```

**Other clients** (Claude Desktop, Cursor, …) take the same command in their JSON config:

```json
{
  "mcpServers": {
    "cysuml": {
      "command": "uvx",
      "args": ["cysuml"]
    }
  }
}
```

**Versions.** `uvx cysuml` runs the newest release: each time the client starts the server, uv asks PyPI and reuses
the answer for up to ten minutes. If you installed it with `uv tool install cysuml`, uvx runs that copy instead;
update it with `uv tool upgrade cysuml`. To stay on one version, put it after the name: `uvx cysuml@0.4.0` (in JSON,
`"args": ["cysuml@0.4.0"]`). The releases are listed in the [release history](https://pypi.org/project/cysuml/#history).

## Use

Ask your assistant for a diagram, for example "draw a class diagram of the order domain with cysUML" or "draw the
checkout flow as a sequence diagram with cysUML". The server tells the assistant how to lay it out, so you don't
have to.

### Class diagrams

The tool is `draw_class_diagram`. The assistant sends boxes with their top-left corners and relations with
optional bend points:

```json
{
  "file_name": "order",
  "classes": [
    {"name": "Order", "left": 0, "top": 0, "attributes": ["-id: long"]},
    {"name": "Customer", "left": 200, "top": 0}
  ],
  "relations": [
    {"kind": "association", "from": "Order", "to": "Customer", "name": "places", "to_multiplicity": "1"}
  ]
}
```

![The class diagram this example draws](https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/order.png)

It gets back the check result, the size and place of every box as drawn, the saved file paths, and the picture.
The check **fails** when boxes overlap, a line runs through a box, a label or another line's arrowhead, or labels
overlap. A relation's name is drawn on top of that relation's line, which breaks around the name, so the stretch of
line it sits on doesn't count as running through it (the rest of that line, its end shapes and other lines still do).
A name with no room on its line (including a line too short to stay visible on both sides of the name), or on a line
that loops back to the same box, goes beside the line, and if putting the names on their lines makes the whole picture
fail more, every name goes beside its line.
Crossing lines and the picture size are reported but don't fail. Inheritance lines from several children to
one parent may join into one trunk that shares a single triangle (realization lines too, but not mixed with
inheritance); the `relations` argument description tells the assistant how to give the bend points for it. When both
kinds come to one parent, the result lists a point for each kind either side of the point the parent's lines aim at
(usually its middle); a line whose last bend point sits right below its kind's point goes straight up to it, so the
two triangles sit side by side. A parent too narrow for two triangles (a class drawn narrower than 48px, or in the
package, component and deployment tools an icon-style artifact) gets no points.

Relations must follow UML notation, and the tool rejects the input otherwise: a generalization joins two boxes of the
same kind (a class and an abstract class count as one kind), never runs in a cycle, and neither a generalization nor a
realization points back to its own box. A realization made by an interface, or one that ends on something other than
an interface, is drawn and reported as a notice. The package, component and deployment tools follow the same rules.
There a package or a provided interface ball is never an end of a generalization, a realization made by either of
them gets a notice, and a realization from a class to a component (the class realizes the component) does not. Icon
notations of components and artifacts count as the same kind as the plain ones.

### Package diagrams

The tool is `draw_package_diagram`. It draws packages and the dependencies between them, with classes and packages
inside packages, and takes components, artifacts and nodes in the same picture. Every element has a `kind`. An element
names the one it sits in with `in`, and the outer element grows right and down to cover it:

```json
{
  "file_name": "packages",
  "elements": [
    {"kind": "package", "name": "web", "left": 0, "top": 0},
    {"kind": "class", "name": "OrderController", "in": "web", "left": 20, "top": 44},
    {"kind": "package", "name": "domain", "left": 0, "top": 180},
    {"kind": "class", "name": "Order", "in": "domain", "left": 20, "top": 224},
    {"kind": "class", "name": "Customer", "in": "domain", "left": 200, "top": 224}
  ],
  "relations": [
    {"kind": "dependency", "from": "web", "to": "domain", "stereotype": "use"},
    {"kind": "association", "from": "Order", "to": "Customer", "name": "places", "to_multiplicity": "1"}
  ]
}
```

![The package diagram this example draws](https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/packages.png)

It gets back the same things as the class diagram tool, with the place of every element (and, for a package, the
point its lines aim at, since that is not the middle of the package). Besides the class diagram
checks, the check fails when an element inside another sits too close to its edge or name tab, or a line runs along
the edge of a package it starts or ends in, or through a package's name tab.

Components and artifacts can also be drawn in icon notation. `component_icon` is the UML 1 component: a box with two
small rectangles across its left edge, which lines may not cross. `artifact_icon` is a folded-page icon with the name
(often a file name) outside it, on the side `name_side` gives.

### Component diagrams

The tool is `draw_component_diagram`. It draws components with the interfaces they provide, the artifacts that
implement them, and the classes that realize them. It takes every element of the package diagram tool (icon notations included), plus
`lollipop`: a provided interface drawn as a small circle with its name outside (`name_side` puts the name below,
above, left or right of the circle). The providing component joins the circle with an `association`, drawn without
an arrowhead in this tool unless `navigable` is given, and each user points at the circle with a `dependency`:

```json
{
  "file_name": "components",
  "elements": [
    {"kind": "package", "name": "web", "left": 0, "top": 0},
    {"kind": "component", "name": "OrderController", "in": "web", "left": 20, "top": 44},
    {"kind": "component", "name": "AdminController", "in": "web", "left": 220, "top": 44},
    {"kind": "package", "name": "service", "left": 0, "top": 220},
    {"kind": "component", "name": "OrderService", "in": "service", "left": 110, "top": 324},
    {"kind": "lollipop", "name": "OrderApi", "in": "service", "left": 70, "top": 264, "name_side": "left"},
    {"kind": "artifact", "name": "order-service.jar", "left": 400, "top": 324}
  ],
  "relations": [
    {"kind": "association", "from": "OrderService", "to": "OrderApi"},
    {"kind": "dependency", "from": "OrderController", "to": "OrderApi"},
    {"kind": "dependency", "from": "AdminController", "to": "OrderApi"},
    {"kind": "dependency", "from": "order-service.jar", "to": "OrderService", "stereotype": "manifest"}
  ]
}
```

![The component diagram this example draws](https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/components.png)

It gets back the same things as the package diagram tool, and for each circle the place of the circle alone next to
the place of the circle with its name. The checks are the same: a line through a circle or its name fails.

A user of an interface can also be drawn as a socket. A `requires` relation from the user to the circle is a solid
line that stops short of the circle and ends in a half circle wrapped around it (ball and socket). Its `to` must be a
`lollipop` and its `from` must not be one. A circle takes one socket, since two half circles overlap, so any other
user points at the circle with a `dependency`. A line that touches a half circle fails. With the icon notations,
the same tool draws a textbook-style picture of UML 1 components and folded-page artifacts:

```json
{
  "file_name": "billing",
  "elements": [
    {"kind": "artifact_icon", "name": "Billing.exe", "left": 38, "top": 0, "name_side": "right"},
    {"kind": "component_icon", "name": "Billing", "left": 0, "top": 110},
    {"kind": "lollipop", "name": "IBilling", "left": 190, "top": 124},
    {"kind": "component_icon", "name": "Register", "stereotype": "component", "left": 320, "top": 103},
    {"kind": "component_icon", "name": "Course", "left": 0, "top": 260},
    {"kind": "artifact_icon", "name": "Course.dll", "left": 24, "top": 380}
  ],
  "relations": [
    {"kind": "dependency", "from": "Billing.exe", "to": "Billing", "stereotype": "manifest"},
    {"kind": "association", "from": "Billing", "to": "IBilling"},
    {"kind": "requires", "from": "Register", "to": "IBilling"},
    {"kind": "dependency", "from": "Register", "to": "Course", "via": [[385, 284]]},
    {"kind": "dependency", "from": "Course.dll", "to": "Course", "stereotype": "manifest"}
  ]
}
```

![The component diagram this example draws](https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/billing.png)

### Deployment diagrams

The tool is `draw_deployment_diagram`. It shows which computers (nodes) the software runs on: components and
artifacts sit inside nodes with `in`, and a node can sit inside another node. It takes the same elements as the package
diagram tool, icon notations included. A communication path between nodes is an `association` with the protocol as its `name`. This tool draws
every association without an arrowhead (between classes too) unless `navigable` says otherwise. A «deploy» arrow from
an element outside a node is a `dependency` with `"stereotype": "deploy"`:

```json
{
  "file_name": "deployment",
  "elements": [
    {"kind": "node", "name": "PC", "stereotype": "device", "left": 0, "top": 0, "height": 220},
    {"kind": "component", "name": "Browser", "in": "PC", "left": 20, "top": 66},
    {"kind": "node", "name": "App Server", "stereotype": "device", "left": 240, "top": 0, "height": 220},
    {"kind": "node", "name": "Tomcat", "stereotype": "executionEnvironment", "in": "App Server", "left": 260, "top": 66},
    {"kind": "component", "name": "OrderService", "in": "Tomcat", "left": 280, "top": 132},
    {"kind": "node", "name": "DB Server", "stereotype": "device", "left": 620, "top": 0, "height": 220},
    {"kind": "artifact", "name": "orders.db", "in": "DB Server", "left": 640, "top": 66},
    {"kind": "artifact", "name": "order.war", "left": 310, "top": 280}
  ],
  "relations": [
    {"kind": "association", "from": "PC", "to": "App Server", "name": "HTTPS"},
    {"kind": "association", "from": "App Server", "to": "DB Server", "name": "JDBC"},
    {"kind": "dependency", "from": "order.war", "to": "Tomcat", "stereotype": "deploy"}
  ]
}
```

![The deployment diagram this example draws](https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/deployment.png)

It gets back the same things as the package diagram tool, and the check fails in the same cases, such as a
communication path running through a node it does not connect or through an element inside one.

### Use case diagrams

The tool is `draw_use_case_diagram`. It draws actors, use cases and the system boundary, joined by associations,
«include» and «extend» dependencies, and generalizations. Use cases sit inside the system boundary with `in`. Actors
stand outside it and write their name beside the figure, on the side `name_side` gives:

```json
{
  "file_name": "use-cases",
  "elements": [
    {"kind": "system", "id": "shop", "name": "Online shop", "left": 160, "top": 0},
    {"kind": "use_case", "name": "Browse items", "in": "shop", "left": 200, "top": 50},
    {"kind": "use_case", "name": "Place order", "in": "shop", "left": 200, "top": 150},
    {"kind": "use_case", "name": "Pay", "in": "shop", "left": 420, "top": 150},
    {"kind": "actor", "name": "Customer", "left": 0, "top": 130, "name_side": "left"},
    {"kind": "actor", "name": "Bank", "left": 660, "top": 157, "name_side": "right"}
  ],
  "relations": [
    {"kind": "association", "from": "Customer", "to": "Browse items"},
    {"kind": "association", "from": "Customer", "to": "Place order"},
    {"kind": "dependency", "from": "Place order", "to": "Pay", "stereotype": "include"},
    {"kind": "association", "from": "Pay", "to": "Bank"}
  ]
}
```

![The use case diagram this example draws](https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/use-cases.png)

It gets back the same things as the package diagram tool. An actor's place covers the figure and its name, and the
figure's own place comes after it. The check is the same as for package diagrams, and it also fails when a line runs
through an actor's name or the name at the top of the system boundary. Generalization lines to one parent may share
one trunk, as inheritance lines do in class diagrams.

Elements and relations must follow UML notation, and the tool rejects the input otherwise. An actor stays outside the
system boundary, and no relation of any kind ends on the system boundary. An association joins an actor and a use
case, or two use cases whose boundaries differ (different boundaries, or one inside a boundary and one outside); it
never joins two actors, two use cases of the same boundary, or two use cases both outside any boundary. A
generalization joins two actors or two use cases and never runs in a cycle or back to itself. «include» and «extend»
go only on dependencies between use cases; a use case never includes or extends itself, and neither includes nor
extends run in a cycle.

### State diagrams

The tool is `draw_state_diagram`. It draws start and end points, states and choice diamonds joined by transitions. A
state lists its `entry /`, `do /` and `exit /` lines in `actions`, written as given, and can hold other states with
`in`. Start and end points and choices have no name, so they get an `id` for transitions to point to. The transition
`name` is written as given too, brackets and slash included:

```json
{
  "file_name": "order-states",
  "elements": [
    {"kind": "initial", "id": "start", "left": 85, "top": 0},
    {"kind": "state", "name": "Waiting", "left": 25, "top": 60, "width": 140},
    {"kind": "state", "name": "Checking", "left": 25, "top": 180, "width": 140,
     "actions": ["entry / reserve stock", "do / wait for payment"]},
    {"kind": "final", "id": "end", "left": 83, "top": 340}
  ],
  "relations": [
    {"from": "start", "to": "Waiting"},
    {"from": "Waiting", "to": "Checking", "name": "order [in stock] / accept"},
    {"from": "Waiting", "to": "Waiting", "name": "tick", "via": [[190, 68], [190, 92]]},
    {"from": "Checking", "to": "end", "name": "paid"}
  ]
}
```

![The state diagram this example draws](https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/order-states.png)

It gets back the same things as the package diagram tool. The check also fails when a line runs through the name and
actions of a state it starts or ends in, or a label sits on them.

### Activity diagrams

The tool is `draw_activity_diagram`. It draws start and end points, actions, and decision and merge diamonds joined
by flows. The guard of a flow out of a decision goes in its `name`, brackets included:

```json
{
  "file_name": "order-flow",
  "elements": [
    {"kind": "initial", "id": "start", "left": 140, "top": 0},
    {"kind": "action", "name": "Take order", "left": 95, "top": 60, "width": 110},
    {"kind": "decision", "id": "stock?", "left": 135, "top": 150},
    {"kind": "action", "name": "Ship", "left": 0, "top": 230},
    {"kind": "action", "name": "Restock", "left": 200, "top": 230},
    {"kind": "merge", "id": "done?", "left": 135, "top": 320},
    {"kind": "final", "id": "end", "left": 138, "top": 400}
  ],
  "relations": [
    {"from": "start", "to": "Take order"},
    {"from": "Take order", "to": "stock?"},
    {"from": "stock?", "to": "Ship", "name": "[in stock]", "via": [[45, 165]]},
    {"from": "stock?", "to": "Restock", "name": "[out of stock]", "via": [[245, 165]]},
    {"from": "Ship", "to": "done?", "via": [[45, 335]]},
    {"from": "Restock", "to": "done?", "via": [[245, 335]]},
    {"from": "done?", "to": "end"}
  ]
}
```

![The activity diagram this example draws](https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/order-flow.png)

It gets back the same things as the package diagram tool, and checks the same way.

### Sequence diagrams

The tool is `draw_sequence_diagram`. The assistant sends no coordinates: only the participants, the messages in
order, frames (`loop`, `opt`, `alt`) that cover a range of messages, `ref` boxes placed before a message, and notes
(`notes`). cysUML spaces the lifelines to fit the text and draws the activation bars:

```json
{
  "file_name": "checkout",
  "participants": [{"name": "Customer", "kind": "actor"}, {"name": "Shop"}, {"name": "Payment"}],
  "messages": [
    {"from": "Customer", "to": "Shop", "name": "order()"},
    {"from": "Shop", "to": "Payment", "name": "pay(amount)"},
    {"from": "Payment", "to": "Shop", "kind": "reply", "name": "receipt"},
    {"from": "Shop", "to": "Customer", "kind": "reply"}
  ],
  "frames": [{"kind": "opt", "first": 1, "last": 2, "condition": "paid by card"}]
}
```

![The sequence diagram this example draws](https://raw.githubusercontent.com/yschoi9733/cysUML/main/docs/images/checkout.png)

A lifeline can call itself: a call whose `from` and `to` name the same participant is a self-call. The bar of a
self-call ends short, so no other message can go inside a self-call. Every message after a self-call, even the next one
the same lifeline sends, is drawn after the self-call has ended. So write what happens inside a self-call in a note
that names the call. The tool rejects a self-call by an actor, and a `reply` or `create` message whose `from` and `to`
are the same. Notes belong to no message: the tool draws them below the lifelines in the same picture, in order.

The assistant gets back the check result, the saved file paths, and the picture. As cysUML does the layout, a failed
check is a cysUML bug. Each finding still says what to change in the input to get around it: the order of participants
or messages, the messages a frame covers, shorter text, or splitting the diagram.

### All tools

- **Saved to** `out_dir`, or `diagrams/` under the server's working folder when `out_dir` is not given. The same
  `file_name` overwrites the picture and its input file (below). Some clients start servers in a folder you can't
  write to (such as `/`); the tool then answers with an error, and the assistant should pass an `out_dir`.
- **Input file** `<file_name>.cysuml.json` is saved next to the picture: the tool name and the input that drew it,
  without `out_dir`. To change a diagram later, the assistant reads that file, edits it, and draws it again with
  `out_dir` set to the file's folder; the file as it is draws the same picture. The `.cysuml.json` ending keeps it apart
  from other tools' files such as `package.json`.
- **Returned picture** is shrunk to 1568 px on its long side when it is bigger. The saved picture keeps its full size.

The full input format is in each tool's argument descriptions, which your client hands to the assistant.

### Choosing a model

Four Claude models were given 26 diagrams of 7 kinds (2–36 elements) with every position removed, and each drew until
the check passed (at most 10 draws). One run is one diagram drawn until it passes or stops. Sequence diagrams were left
out, as cysUML lays them out itself. Effort was varied too: how much the model thinks before it answers, which Claude
Code sets with `--effort` (not every client lets you set it).

A draw counts as a pass only if it passes the check and still draws the diagram as given. 11 of the 606 draws that
passed the check had changed the diagram instead, for example by removing every arrowhead with `navigable: none` or by
dropping a state's actions; in one run the model then drew it again as given and passed. In all, 15 of 609 runs did
not pass: 10 because of such a change, 4 with Haiku at low or medium effort (one of them passed only after the 10-draw
limit), and 1 with Fable that hit the cost limit set on each run. Every model passed each of the 26 diagrams at least
once, except Haiku on one diagram that was run only once.

The models differ in how many draws they need, and in how often the first picture they draw already passes. At high
effort:

| Model | Passed on the first draw | Average draws to pass | Average cost per run |
|---|---|---|---|
| Claude Haiku 5.5 | 25 of 66 runs | 1.2–2.5 | $0.003–0.11 |
| Claude Sonnet 5.5 | 26 of 60 runs | 1.2–2.4 | $0.04–0.63 |
| Claude Opus 5.5 | 41 of 60 runs | 1.2–1.4 | $0.08–1.34 |
| Claude Fable 5.2 | 52 of 60 runs | 1.1–1.2 | $0.14–2.41 |

The left end of each range is for diagrams of 2–8 elements, the right end for 31–36 elements. Average draws count only
the runs that passed. At high effort, each model ran the 9 diagrams in the English and Korean READMEs once (the four
before-and-after pictures, two in each, count as one diagram, and the sequence diagram is left out) and 17 larger ones
three times (60 runs); Haiku ran each of the three largest twice more (66). With the low- and medium-effort runs, that
makes 609. Most diagrams ran three times per model and effort, so small differences may be chance.

- To keep costs low, use Haiku 5.5 at high effort. It passed 63 of 66 runs (the 3 misses changed the diagram) but
  redrew the most; lower effort cost about the same and failed 4 runs.
- If every run must draw the diagram as given, use Opus 5.5 at high effort: it passed all 60 runs and never changed a
  diagram.
- If passing on the first draw matters most, use Fable 5.2: it did so most often. At medium effort it cost about half
  as much and, on diagrams of 11–23 elements, still passed on the first draw more often than Opus 5.5 at high effort,
  which cost about the same. Above 30 elements, Opus 5.5 at medium effort matched Fable 5.2 at high effort (6 of 9 on
  the first draw) for less than half the cost ($0.73 vs $2.41 a run). On those diagrams, Fable 5.2's high-effort average ($2.41) includes
  two runs that went over the cost limit, one of them the failed run above; without them it is $1.67, still more than
  twice the $0.73 of Opus 5.5 at medium effort.

Measured on 2026-11-18 with Claude Code and cysUML 0.2.1 (`f2fb245`), whose tool descriptions and results were still in
Korean, at Claude API prices; other clients or subscription plans may cost differently. Only Claude models were measured. The runs did not block effort set in the shell or in settings files
(the shell had `CLAUDE_EFFORT=xhigh`, and the settings set Opus 5.5 to xhigh and Fable 5.2 to high) and did not log the
effort used; for every model, run times rise with each effort level, so the `--effort` flag appears to have applied. The method, the low- and medium-effort tables, run times, and the
commands to measure again are in
[`bench/RESULTS.md`](https://github.com/yschoi9733/cysUML/blob/main/bench/RESULTS.md) (in Korean).

## Develop

```
uv sync
uv run pytest
```

To try your working copy in Claude Code, register it under another name:

```
claude mcp add cysuml-dev -- uv run --directory /path/to/cysUML cysuml
```

To try the latest `main` before it is released, use `uvx --from git+https://github.com/yschoi9733/cysUML cysuml`.

The pictures in the English and Korean READMEs live in `docs/images/` and are drawn with
`uv run python scripts/readme_images.py`. The example pictures under [Use](#use) are drawn from the JSON examples above,
so run it after changing one. The before/after pictures at the top of both READMEs are drawn from their input files,
`docs/images/first-try.cysuml.json` and the like: edit those, then run it. The comparison picture at the top is the
exception: it needs PlantUML (Java and Graphviz) and mermaid-cli, so it is drawn separately with
`uv run python scripts/compare_images.py <plantuml.jar> <mermaid-cli folder>` (see the top of that script) from
`docs/images/vs-auto-layout.*`.

Issues and pull requests are welcome, in English or Korean.
[CONTRIBUTING.md](https://github.com/yschoi9733/cysUML/blob/main/CONTRIBUTING.md) says what to include when you report
a problem with a drawing, and how to title a pull request.

## License

cysUML is under the [MIT License](https://github.com/yschoi9733/cysUML/blob/main/LICENSE). The bundled fonts are
Liberation Sans and Noto Sans KR, both under the SIL Open Font License 1.1 (see
[`LiberationSans-LICENSE.txt`](https://github.com/yschoi9733/cysUML/blob/main/src/cysuml/fonts/LiberationSans-LICENSE.txt)
and [`NotoSansKR-LICENSE.txt`](https://github.com/yschoi9733/cysUML/blob/main/src/cysuml/fonts/NotoSansKR-LICENSE.txt)).
