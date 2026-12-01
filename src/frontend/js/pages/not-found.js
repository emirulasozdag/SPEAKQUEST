// 404 page (#118): the way back goes into the game for a logged-in player, to the landing page otherwise.

import { homeFor } from "../components/navigation.js";
import { hasValidSession } from "../state.js";

const loggedIn = hasValidSession();
const home = document.querySelector("#not-found-home");
home.href = homeFor(loggedIn);
home.textContent = loggedIn ? "Back to the game" : "Go to the start page";
