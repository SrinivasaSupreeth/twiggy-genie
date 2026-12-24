// The Genie web page: login, chat, visible tool calls, live cart and order tracking.
const $ = (id) => document.getElementById(id);
const ALLERGENS = { peanut: "Peanut", tree_nut: "Tree nuts", dairy: "Dairy", gluten: "Gluten", soy: "Soy", egg: "Egg", shellfish: "Shellfish" };
const DIETS = { veg: "Vegetarian", jain: "Jain", eggetarian: "Veg and egg", nonveg: "Eats everything" };
const STEPS = { PLACED: "Order placed", ACCEPTED: "Restaurant accepted", PREPARING: "Being cooked", OUT_FOR_DELIVERY: "On the way", DELIVERED: "Delivered" };
const IDEAS = ["Something spicy under ₹300", "A light lunch", "Dessert under ₹200", "Kuch achha biryani dikhao"];

/** Shown in the language list, so people can find their own language. */
const LANGUAGES = { English: "English", Hindi: "हिन्दी", Hinglish: "Hinglish", Telugu: "తెలుగు", Kannada: "ಕನ್ನಡ", Tamil: "தமிழ்", Marathi: "मराठी", Punjabi: "ਪੰਜਾਬੀ" };

let token = localStorage.getItem("token");
let me = null;
let sending = false;

// ---------- Small helpers ----------

/** Make an element. Text is always added as text, never as HTML, so nothing in it can run as code. */
function el(tag, className = "", ...children) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.append(...children);
  return node;
}

async function api(path, method = "GET", body) {
  const reply = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", ...(token && { Authorization: `Bearer ${token}` }) },
    body: body && JSON.stringify(body),
  });
  if (reply.status === 401 && token) { logout(); throw new Error("Please log in again"); }
  if (!reply.ok) {
    const { detail } = await reply.json().catch(() => ({}));
    throw new Error(typeof detail === "string" ? detail : detail?.[0]?.msg || "Something went wrong. Please try again.");
  }
  return reply;
}

/** Read events one by one while the server is still sending them. */
async function readEvents(reply, onEvent) {
  const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
  let waiting = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) return;
    const parts = (waiting + value).split("\n\n");
    waiting = parts.pop();
    for (const part of parts) if (part.startsWith("data: ")) onEvent(JSON.parse(part.slice(6)));
  }
}

// ---------- The login background ----------

const CRAVINGS = [
  ["Something spicy", "కారంగా ఏదైనా", "कुछ मीठा", "ಬಿಸಿ ಬಿಸಿ ದೋಸೆ"],
  ["சூடான இட்லி", "Under ₹300", "झणझणीत मिसळ", "Kuch teekha"],
  ["Make it two", "వేడి వేడి బిర్యానీ", "ਗਰਮ ਪਰਾਂਠਾ", "A light lunch"],
];
const FOODS = ["chilli", "jalebi", "samosa", "idli", "bowl"];

function food(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#food-${name}`);
  svg.append(use);
  return svg;
}

/** Each lane holds the same words twice, so it can slide by half its width and repeat without a jump. */
function paintWall() {
  for (let row = 0; row < 11; row++) {
    const words = CRAVINGS[row % 3];
    const half = () => el("div", "", ...[...words, ...words].flatMap((word, i) => [el("span", "", word), food(FOODS[(row + i) % 5])]));
    const lane = el("div", "lane", half(), half());
    lane.style.animationDelay = `${-row * 9}s`;
    $("wall").append(lane);
  }
}
paintWall();

// ---------- Log in, sign up, profile ----------

function fillProfileForm(box, user) {
  box.replaceChildren($("profile-template").content.cloneNode(true));
  const chips = box.querySelector(".chips");
  for (const [value, label] of Object.entries(ALLERGENS)) {
    const input = el("input");
    Object.assign(input, { type: "checkbox", name: "allergen", value, checked: user?.allergens.includes(value) || false });
    chips.append(el("label", "", input, label));
  }
  if (!user) return;
  for (const name of ["diet", "city", "address", "budget"]) box.querySelector(`[name=${name}]`).value = user[name] ?? "";
  box.querySelector("[name=other]").value = user.allergens.filter((a) => !ALLERGENS[a]).join(", ");
}

function readProfileForm(form) {
  const data = new FormData(form);
  return {
    language: me?.language || "English",
    diet: data.get("diet"), city: data.get("city"), address: data.get("address") || null,
    budget: Number(data.get("budget")) || null,
    allergens: [...data.getAll("allergen"), ...data.get("other").split(",")].filter((a) => a.trim()),
  };
}

function chooseTab(signup) {
  $("tab-login").setAttribute("aria-selected", !signup);
  $("tab-signup").setAttribute("aria-selected", signup);
  $("signup-only").hidden = !signup;
  $("signup-only").replaceChildren();
  if (signup) fillProfileForm($("signup-only"));
  $("door-go").textContent = signup ? "Sign up" : "Log in";
  $("door-form").password.autocomplete = signup ? "new-password" : "current-password";
  $("door-form").querySelector(".problem").textContent = "";
}
$("tab-login").onclick = () => chooseTab(false);
$("tab-signup").onclick = () => chooseTab(true);

async function enter(path, body, problem, button) {
  problem.textContent = "";
  button.disabled = true;
  try {
    token = (await (await api(path, "POST", body)).json()).token;
    localStorage.setItem("token", token);
    await start();
  } catch (error) { token = null; problem.textContent = error.message; }
  button.disabled = false;
}

$("door-form").onsubmit = (event) => {
  event.preventDefault();
  const form = event.target;
  const signup = !$("signup-only").hidden;
  const body = { email: form.email.value, password: form.password.value, ...(signup && readProfileForm(form)) };
  enter(signup ? "/api/signup" : "/api/login", body, form.querySelector(".problem"), $("door-go"));
};
$("demo").onclick = () => enter(
  "/api/eval/token", { diet: "veg", allergens: ["peanut"], city: "Bengaluru", budget: 500 },
  $("door-form").querySelector(".problem"), $("demo"),
);

function logout() {
  localStorage.removeItem("token");
  token = me = null;
  $("profile-box").close();
  $("app").hidden = true;
  $("door").hidden = false;
}
$("logout").onclick = logout;

function showProfile() {
  const allergies = me.allergens.map((a) => ALLERGENS[a] || a).join(", ").toLowerCase();
  $("profile").textContent = `${DIETS[me.diet]}, ${me.city}${allergies ? `, no ${allergies}` : ""}`;
  $("language").replaceChildren(...me.languages.map((name) => new Option(LANGUAGES[name], name)));
  $("language").value = me.language;
}
/** The server sends the languages of the user's city and saves the choice. */
$("language").onchange = async (event) => {
  try { me = await (await api("/api/me", "PUT", { ...me, language: event.target.value })).json(); }
  catch (error) { add(el("div", "msg error", error.message)); }
  showProfile();
};
$("profile").onclick = () => { fillProfileForm($("profile-fields"), me); $("profile-box").showModal(); };
$("profile-close").onclick = () => $("profile-box").close();
$("profile-form").onsubmit = async (event) => {
  event.preventDefault();
  const problem = event.target.querySelector(".problem");
  problem.textContent = "";
  try {
    me = await (await api("/api/me", "PUT", readProfileForm(event.target))).json();
    showProfile();
    if (!document.querySelector(".me")) { $("messages").replaceChildren(); hello(); } // the greeting names the profile
    $("profile-box").close();
  } catch (error) { problem.textContent = error.message; }
};

// ---------- The bill (cart and preview) ----------

function billLines(cart) {
  const lines = cart.items.map((i) => el("div", "line", `${i.quantity} × ${i.name}`, el("i"), `₹${i.unit_price * i.quantity}`));
  return [...lines, el("div", "line total", "Total", el("i"), `₹${cart.total}`)];
}

function showCart(cart) {
  const count = cart.items.reduce((sum, i) => sum + i.quantity, 0);
  $("cart-toggle").textContent = count ? `Cart (${count})` : "Cart";
  const bill = el("div", "bill", el("h2", "", cart.restaurant || "Your cart"));
  if (count) bill.append(...billLines(cart), el("p", "small", `Arrives in about ${cart.eta_minutes} minutes`));
  else bill.append(el("p", "small", "Empty for now. Tell Genie what you want to eat."));
  $("bill").replaceChildren(bill);
}
const loadCart = async () => showCart(await (await api("/api/cart")).json());
$("cart-toggle").onclick = () => $("bill").classList.toggle("open");

function previewCard(preview) {
  const card = el("div", "bill preview", el("h2", "", `Check your order from ${preview.restaurant}`), ...billLines(preview));
  card.append(el("p", "small", `To ${preview.address}, in about ${preview.eta_minutes} minutes`));
  for (const warning of preview.warnings) card.append(el("p", "warn", warning));
  return card;
}

/** The Yes button only sends "yes" as a chat message. The server still does every check. */
function addYesButtons(card) {
  const yes = el("button", "main", "Yes, place it");
  const no = el("button", "", "Change something");
  yes.onclick = () => send("yes");
  no.onclick = () => $("text").focus();
  card.append(el("div", "row", yes, no));
}
const removeYesButtons = () => document.querySelectorAll(".preview .row, .ask-again").forEach((n) => n.remove());

function secondYes(result) {
  const card = el("div", "bill preview ask-again", el("h2", "", `₹${result.total} is a big order`),
    el("p", "", "Nothing is ordered yet. Please confirm once more."));
  addYesButtons(card);
  return card;
}

// ---------- Order tracking ----------

async function trackOrder(orderId) {
  const card = el("div", "track", el("h2", "", "Your order"));
  const list = el("ol");
  card.append(list);
  add(card);
  try {
    await readEvents(await api(`/api/orders/${orderId}/live`), (order) => {
      if (order.status === "CANCELLED") return list.replaceChildren(el("li", "now", "Order cancelled"));
      const names = Object.keys(STEPS);
      const now = names.indexOf(order.status);
      list.replaceChildren(...names.map((name, i) => el("li", `${i <= now ? "done" : ""} ${i === now ? "now" : ""}`, STEPS[name])));
      scrollDown();
    });
  } catch { card.append(el("p", "small", "Live updates stopped. Ask Genie where your order is.")); }
}

// ---------- Chat ----------

function scrollDown() { $("messages").scrollTop = $("messages").scrollHeight; }
function add(node) { $("messages").append(node); scrollDown(); return node; }

/** Turns "- item" lines into a list and **word** into bold. */
function writeText(box, text) {
  const bold = (line) => line.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? el("strong", "", part) : part));
  box.replaceChildren();
  for (const line of text.split("\n")) {
    const item = line.match(/^\s*[-*•]\s+(.*)/);
    if (item) {
      if (box.lastChild?.tagName !== "UL") box.append(el("ul"));
      box.lastChild.append(el("li", "", ...bold(item[1])));
    } else if (line.trim()) box.append(el("p", "", ...bold(line)));
  }
}

function describe(name, a = {}) {
  const filters = [a.query, a.cuisine, a.veg_only && "veg", a.max_price && `up to ₹${a.max_price}`, a.min_spice && "spicy",
    a.max_spice != null && "mild", a.max_eta_minutes && `within ${a.max_eta_minutes} min`, a.min_rating && `rated ${a.min_rating}+`].filter(Boolean);
  return {
    search_restaurants: `Searched ${filters.join(", ") || "all dishes"}`, get_menu: `Read the menu of ${a.restaurant_id}`,
    add_to_cart: `Added ${a.quantity || 1} to the cart`, update_cart_item: a.quantity ? `Changed the quantity to ${a.quantity}` : "Removed a dish",
    view_cart: "Looked at the cart", preview_order: "Prepared the order preview", place_order: "Asked to place the order",
    track_order: "Checked the order", cancel_order: "Asked to cancel the order",
  }[name] || name;
}

/** One line for each tool call. Click it to see exactly what was sent and what came back. */
function traceLine(name, args) {
  const title = el("summary", "", `${describe(name, args)}…`);
  const box = el("details", "trace", title);
  box.finish = (ok, result) => {
    title.textContent = ok ? describe(name, args) : `Refused. ${String(result).replace(/^Error executing tool \w+: /, "")}`;
    if (!ok) title.className = "bad";
    box.append(el("pre", "", `${name}(${JSON.stringify(args)})\n\n${JSON.stringify(result, null, 2)}`));
  };
  return box;
}

function showIdeas(show) {
  $("ideas").replaceChildren(...(show ? IDEAS : []).map((idea) => {
    const button = el("button", "", idea);
    button.type = "button";
    button.onclick = () => send(idea);
    return button;
  }));
}

// ---------- Voice: the browser turns speech into text, and text into speech ----------

const VOICES = { English: "en-IN", Hindi: "hi-IN", Hinglish: "hi-IN", Telugu: "te-IN", Kannada: "kn-IN", Tamil: "ta-IN", Marathi: "mr-IN", Punjabi: "pa-IN" };
const Listener = window.SpeechRecognition || window.webkitSpeechRecognition;
const MIC_PROBLEMS = {
  "not-allowed": "The microphone is blocked. Allow it in the browser's address bar.",
  "no-speech": "I did not hear anything. Tap the microphone and try again.",
  "language-not-supported": "This browser cannot listen in this language. Choose English or Hindi, or type.",
  network: "Voice needs an internet connection. You can type instead.",
};
let listening = null;
$("mic").hidden = !Listener; // for example, Firefox cannot listen

$("mic").onclick = () => {
  window.speechSynthesis?.cancel();
  if (listening) return listening.stop();
  if (sending) return;
  const ear = listening = new Listener();
  ear.lang = VOICES[me.language];
  ear.interimResults = true; // show the words while the user is still speaking
  let heard = "", problem = "";
  ear.onresult = (event) => { heard = [...event.results].map((r) => r[0].transcript).join(""); $("text").value = heard; };
  ear.onerror = (event) => { problem = event.error; };
  ear.onend = () => {
    listening = null;
    $("mic").classList.remove("on");
    if (problem && problem !== "aborted") add(el("div", "msg error", MIC_PROBLEMS[problem] || "The microphone did not work. You can type instead."));
    else if (heard.trim()) { $("text").value = ""; send(heard, true); } // sent as a normal message, so every check still runs
  };
  $("mic").classList.add("on");
  ear.start();
};

function speak(text) {
  const speech = window.speechSynthesis;
  if (!speech || !text) return;
  const lang = VOICES[me.language];
  const voices = speech.getVoices();
  const voice = voices.find((v) => v.lang.replace("_", "-") === lang) || voices.find((v) => v.lang.startsWith(lang.slice(0, 2)));
  if (voices.length && !voice) return add(el("div", "took", `This device has no ${me.language} voice, so Genie cannot read this aloud.`));
  // one line at a time, because Chrome can stop in the middle of a long text
  for (const line of text.replace(/\*\*/g, "").split("\n").map((l) => l.replace(/^\s*[-*•]\s+/, "")).filter(Boolean)) {
    const words = new SpeechSynthesisUtterance(line);
    words.lang = lang;
    if (voice) words.voice = voice;
    speech.speak(words);
  }
}

/** spoken = the user talked, so Genie also answers aloud. */
async function send(text, spoken = false) {
  text = text.trim();
  if (!text || sending) return;
  sending = true;
  window.speechSynthesis?.cancel();
  $("composer").querySelector("button").disabled = true;
  removeYesButtons();
  showIdeas(false);
  add(el("div", "msg me", text));
  const thinking = add(el("div", "msg thinking", "Genie is thinking…"));
  const began = Date.now();
  const clock = setInterval(() => { thinking.textContent = `Genie is thinking… ${Math.round((Date.now() - began) / 1000)}s`; }, 1000);
  const lines = {};
  let bubble = null, written = "", card = null, orderId = null, took = "";

  try {
    await readEvents(await api("/api/chat", "POST", { message: text, weather: weathers[me.city] }), (event) => {
      if (event.type === "text") {
        if (!bubble) { bubble = add(el("div", "msg genie")); written = ""; }
        written += event.text;
        writeText(bubble, written);
      } else if (event.type === "tool_start") {
        bubble = null;
        lines[event.id] = add(traceLine(event.name, event.arguments));
      } else if (event.type === "tool_end") {
        lines[event.id].finish(event.ok, event.result);
        if (event.ok) {
          if (["add_to_cart", "update_cart_item", "view_cart", "preview_order"].includes(event.name)) showCart(event.result);
          if (event.name === "preview_order") card = previewCard(event.result);
          if (event.name === "place_order") {
            card = event.result.status === "PLACED" ? null : secondYes(event.result);
            orderId = event.result.order_id;
          }
        }
      } else if (event.type === "error") add(el("div", "msg error", event.text));
      else if (event.type === "done" && event.usage.model) took = `Answered in ${event.usage.seconds} seconds`;
      if (thinking.isConnected) $("messages").append(thinking); // keep it at the bottom
      scrollDown();
    });
  } catch (error) { add(el("div", "msg error", error.message)); }

  clearInterval(clock);
  thinking.remove();
  if (spoken) speak(written);
  if (took) add(el("div", "took", took));
  if (card) { if (!card.querySelector(".row")) addYesButtons(card); add(card); }
  if (orderId) { loadCart(); trackOrder(orderId); }
  sending = false;
  $("composer").querySelector("button").disabled = false;
  $("text").focus();
}

$("composer").onsubmit = (event) => { event.preventDefault(); send($("text").value); if (sending) $("text").value = ""; };
$("new-chat").onclick = async () => { if (sending) return; await api("/api/chat", "DELETE"); $("messages").replaceChildren(); hello(); };

function hello() {
  add(el("div", "msg genie", `Hi! What would you like to eat? I will only suggest food that fits your profile: ${$("profile").textContent}.`));
  showIdeas(true);
  showMoment();
}

const weathers = {}; // city -> answer, so we ask only once for each city

/** Asked from here and not from our server, because the free service limits each address. */
async function getWeather() {
  if (weathers[me.city]) return weathers[me.city];
  try {
    const url = `https://api.open-meteo.com/v1/forecast?latitude=${me.lat}&longitude=${me.lng}&current=temperature_2m,precipitation`;
    const { current } = await (await fetch(url, { signal: AbortSignal.timeout(3000) })).json();
    return weathers[me.city] = { temperature: Math.round(current.temperature_2m), raining: current.precipitation > 0 };
  } catch { return null; } // the server then uses only the time
}

/** Dishes for this time and weather, chosen by the server. A click sends a normal message. */
async function showMoment() {
  const box = add(el("div", "msg genie"));
  try {
    const { now, weather_known, dishes } = await (await api(`/api/suggestions?${new URLSearchParams(await getWeather() || {})}`)).json();
    if (!dishes.length || !box.isConnected) return box.remove();
    box.append(el("p", "", `${now}. These would fit well:`));
    const list = el("div", "picks");
    for (const dish of dishes) {
      const button = el("button", "", el("strong", "", dish.name), el("span", "small", `${dish.restaurant}, ₹${dish.price}, ${dish.eta_minutes} min`));
      button.onclick = () => send(`I want ${dish.name} from ${dish.restaurant}`);
      list.append(button);
    }
    box.append(list);
    if (weather_known) {
      const link = el("a", "", "Weather data by Open-Meteo.com");
      link.href = "https://open-meteo.com/";
      box.append(el("p", "small", link));
    }
    scrollDown();
  } catch { box.remove(); } // suggestions are extra, so the chat works without them
}

// ---------- Start ----------

async function start() {
  me = await (await api("/api/me")).json();
  const saved = await (await api("/api/chat")).json();
  $("door").hidden = true;
  $("app").hidden = false;
  showProfile();
  $("messages").replaceChildren();
  loadCart();
  if (!saved.messages.length) return hello();
  showIdeas(false);
  let preview = null;
  for (const message of saved.messages) {
    if (message.text) {
      const bubble = add(el("div", `msg ${message.role === "user" ? "me" : "genie"}`));
      if (message.role === "user") bubble.textContent = message.text; else writeText(bubble, message.text);
    }
    for (const tool of message.tools) {
      add(traceLine(tool.name, tool.arguments)).finish(tool.ok, tool.result);
      if (tool.ok && tool.name === "preview_order") preview = previewCard(tool.result);
      if (tool.ok && tool.name === "place_order" && tool.result.confirmation_id) preview = secondYes(tool.result);
    }
  }
  if (saved.waiting_for_yes && preview) { if (!preview.querySelector(".row")) addYesButtons(preview); add(preview); }
}

if (token) start().catch(logout); else $("door").hidden = false;
