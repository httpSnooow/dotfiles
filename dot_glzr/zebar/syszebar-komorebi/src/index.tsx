/* @refresh reload */
import "./util/seed-glazewm-preset";
import { render } from "solid-js/web";
import "./index.css";
import App from "./app";

const root = document.getElementById("root");

render(() => <App />, root!);
