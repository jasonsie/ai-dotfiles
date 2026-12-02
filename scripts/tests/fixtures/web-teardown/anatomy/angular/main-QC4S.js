var ke$5={ɵɵdefer:Lv,ɵɵdeferOnIdle:Hv,ɵɵdeferWhen:Pv};
function Lv(e,t,n){le$3(`NgDefer`)}
function yB(){return[{provide:Kn,useFactory:()=>{le$3(`NgHydration`)}}]}
function qA(){return[{provide:Ou,useFactory:()=>{le$3(`NgEventReplay`)}}]}
function EB(){let e=[qA()];e.push(()=>le$3(`NgIncrementalHydration`));return e}
function yr$3(n){return[{provide:Y$3,useFactory:()=>{le$3(`NgHttpTransferCache`)}}]}function vB(){return[()=>le$3(`NgI18nHydration`)]}
function dn$2(...n){let r=[],e=new Set;for(let{ɵproviders:o,ɵkind:s}of n)e.add(s);return ze$5([yB(),e.has(x$2.NoHttpTransferCache)?[]:yr$3({}),e.has(x$2.NoIncrementalHydration)?[]:EB(),r])}
function ss(t,...n){return ze$5([{provide:Je,multi:!0,useValue:t},n.map(e=>e.ɵproviders)])}function Oe$1(t,n){return{ɵkind:t,ɵproviders:n}}function cs(t={}){return Oe$1(4,[])}function vs(t={}){return Oe$1(8,[])}function ms(t){le$3(`NgRouterViewTransitions`);return Oe$1(9,[])}
var Ra=[{path:``,loadComponent:()=>import(`./chunk-HOME.js`),data:{label:`Home`}},{path:`docs/:page`,loadChildren:()=>import(`./chunk-DOCS.js`)}];
var Da=[ss(Ra,cs(),ms({onViewTransitionCreated:t=>{}}),vs())];var Ta={providers:[Da,dn$2()]};
var Sa=[{path:e.PLAYGROUND,loadComponent:()=>import(`./chunk-PLAY.js`)}];var Qn=()=>[import(`./chunk-DEMO.js`).then(e=>e.Demo)];function rr(e){Lv(2,1,Qn)}var ja=fv({type:e,selectors:[[`adev-root`]],ɵcmp:1});
class Versions{remote=gr$3(()=>({url:`${a}/assets/others/versions.json`,transferCache:!1}));search(){return fetch("/api/search?api_key=SECRET-ANATOMY-KEY")}}
Qe$3(ja,Ta).catch(e=>console.error(e));
