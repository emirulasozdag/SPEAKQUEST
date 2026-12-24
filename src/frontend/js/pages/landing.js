// Landing page: only the demo players need a script.

import { showDemoPlayers } from "../components/demo-players.js";

showDemoPlayers({ alertBox: document.querySelector("#demo-alert") });
