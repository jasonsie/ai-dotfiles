import{r as e}from"./vendor.js";
const routes=[{path:"/reports",lazy:()=>import("./reports.js")},{path:"/settings",component:()=>import("./settings.js")}];
createRoot(document.getElementById("root")).render(e(App));
fetch("/api/me",{headers:{authorization:"Bearer SECRET-ANATOMY-BEARER"}});
