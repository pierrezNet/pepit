# Simulated Avro RJ85 { #avro-rj85-simule }

```sh
pepit-simulateur config/avions/rj85-simule   # default profile on the very first start
```

The `config/avions/rj85-simule/` aircraft profile runs the hardware **without a simulator**. The aircraft logic is simulated by Pepit, so you can test a cockpit without starting X-Plane. There is no RJ85 for X-Plane; the cockpit Pepit was written for is an RJ85 cockpit.

| File | Hardware | What it does |
|---|---|---|
| `mcp.yaml` | OpenCockpits MCP | knobs and displays, simulated Avro RJ autopilot modes (`pilote_auto_rj` type) |
| `dme.yaml` | EFDE DME | Collins IND-42C indicator: segment test, ID / KT / MIN, on/off |
| `transpondeur.yaml` | EFDE IO32 | transponder code and mode |

Since there is no simulator, the data is entered in the DME view of the Simulator page: distance, ground speed and identifier of the DME beacon, with a "fly toward the station" option that makes the distance decrease.

The RJ autopilot logic is described in [Control types](../configuration/types.md#pilote-automatique-simule-pilote_auto_rj).
