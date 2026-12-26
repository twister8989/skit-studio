# Model catalog

25 original CC0 models, ready to place at real-world scale. Every model is a group with individually editable parts.

![Skit models, from kitchen fixtures to street and game props](models.png)

## Use a model

Run `./skit-mcp --library library` from the project root. Send either of these requests to the `library` tool to search by keyword or see a model and its named pieces.

```json
{"action":"find","text":"kitchen"}
```

```json
{"action":"show","part":"Dining stool"}
```

Send this to `apply` to place a stool and recolor its cushion. Each child stays editable. Use the original part and piece names from `show`, even when you give the new group a different name.

```json
{
  "commands": [{
    "op": "add",
    "part": "Dining stool",
    "name": "Reading stool",
    "pos": [1.2, 0, 0],
    "turn": [0, 15, 0],
    "paint": {"Dining stool cushion": "#376b77"}
  }],
  "compact": true
}
```

All dimensions below are **width × height × depth**, rounded to the nearest millimeter. Skit commands use meters. Each model’s pivot is at the bottom center of its bounds. For hanging fixtures, subtract their height from the ceiling height to set the Y coordinate. The previews use independent framing.

## Room fittings

| No. | Model | Size in mm | Details |
|---:|---|---|---|
| 01 | [Dining stool](dining-stool.skit) | 391 × 660 × 391 | Splayed ash legs, brass rails and a stitched leather cushion |
| 02 | [Pendant light](pendant-light.skit) | 330 × 780 × 330 | Enamel dome shade with aged brass socket and woven flex |
| 03 | [Recessed light](recessed-light.skit) | 145 × 42 × 145 | Ceiling downlight with a satin trim ring, baffle and warm lens |
| 04 | [Framed door](framed-door.skit) | 976 × 2130 × 181 | Recessed two-panel interior door in a painted casing with brass hardware |
| 05 | [Wall clock](wall-clock.skit) | 320 × 320 × 74 | Brass rim with ivory face, raised batons and individual hands |

## Kitchen fixtures

| No. | Model | Size in mm | Details |
|---:|---|---|---|
| 06 | [Fridge](fridge.skit) | 880 × 1850 × 795 | French door refrigerator with freezer drawers and a recessed dispenser |
| 07 | [Range hood](range-hood.skit) | 900 × 688 × 509 | Wall extractor with a chimney, vent slots, control rail and task lights |
| 08 | [Gas hob](gas-hob.skit) | 610 × 89 × 516 | Four black iron pan supports over a steel cooktop and five front controls |
| 09 | [Drop-in sink](drop-in-sink.skit) | 650 × 220 × 482 | Single drop-in bowl with a broad deck, circular strainer and overflow plate |
| 10 | [Faucet](faucet.skit) | 93 × 383 × 244 | Single lever mixer with arched chrome spout and ceramic hot and cold marks |

## Cookware and accessories

| No. | Model | Size in mm | Details |
|---:|---|---|---|
| 11 | [Kettle](kettle.skit) | 258 × 242 × 201 | Enamel stovetop kettle with a curved walnut bail and polished whistle |
| 12 | [Espresso pot](espresso-pot.skit) | 174 × 192 × 107 | Octagonal stovetop coffee maker with a dark grip and pressure valve |
| 13 | [Stockpot](stockpot.skit) | 341 × 176 × 261 | Two-handled enamel Dutch oven with a stepped lid and brass knob |
| 14 | [Cutting board](cutting-board.skit) | 229 × 27 × 440 | End-grain serving paddle with walnut stripes and a hanging eye |
| 15 | [Soap pump](soap-pump.skit) | 77 × 189 × 99 | Ribbed stoneware dispenser with a brass plunger |

## Home and studio

| No. | Model | Size in mm | Details |
|---:|---|---|---|
| 16 | [Toaster](toaster.skit) | 282 × 190 × 200 | Two-slot enamel toaster with a sliding lever and browning dial |
| 17 | [Microwave](microwave.skit) | 495 × 279 × 385 | Compact oven with an inset dark door, grab bar and twin selector dials |
| 18 | [Potted cactus](potted-cactus.skit) | 217 × 354 × 162 | Prickly pear with coral buds and a flared terra-cotta planter |
| 19 | [Monitor](monitor.skit) | 614 × 473 × 193 | Widescreen monitor on a brushed aluminum pedestal with a slim bezel |
| 20 | [Speakers](speakers.skit) | 454 × 249 × 186 | Bookshelf speaker pair with oak cabinets, woven cones and bronze tweeters |

## Street and game props

| No. | Model | Size in mm | Details |
|---:|---|---|---|
| 21 | [Park bench](park-bench.skit) | 1580 × 864 × 604 | Slatted timber bench with steel armrests and coach bolts |
| 22 | [Street lantern](street-lantern.skit) | 448 × 2810 × 448 | Cast iron park light with a stepped base, caged diffuser and peaked roof |
| 23 | [Fire hydrant](fire-hydrant.skit) | 502 × 755 × 413 | Cast-iron street hydrant with capped outlets, flanged base and safety yellow crown |
| 24 | [Cargo crate](cargo-crate.skit) | 845 × 580 × 617 | Reinforced orange supply box with ribbed panels, side plates and catches |
| 25 | [Treasure chest](treasure-chest.skit) | 779 × 492 × 483 | Arched cedar chest with iron bands, a brass lock plate and side grips |

## More from the shelf

Use `{"action":"find"}` to list the full installed collection, including existing models and motions. To share your own model, follow [the contribution guide](CONTRIBUTING.md).

The [BlenderKit model catalog](https://www.blenderkit.com/asset-gallery?query=category_subtree%3Amodel) informed the choice of categories, including architecture, furniture, lighting, kitchen appliances and street fixtures. All 25 assets were modeled in Skit and released under [CC0](https://creativecommons.org/publicdomain/zero/1.0/). No third-party models or textures are bundled.
