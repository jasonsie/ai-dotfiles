import {feature} from "./chunk-feature.js";
const settings = {apiKey: "SECRET-INSPECT-APIKEY", theme: "dark"};
const prices = () => fetch("https://api.shop.example/v1/prices", {headers: {Authorization: "Bearer SECRET-INSPECT-BEARER"}});
feature(settings);
