import { bindAuth } from "./auth.js";
import { startRouter } from "./router.js";
import { bindChrome } from "./ui.js";

bindChrome();
bindAuth();
startRouter();
