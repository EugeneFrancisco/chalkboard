const select = selector => document.querySelector(selector);
const promptBox = select("#prompt");
const model = select("#model");
const viewer = select("#viewer");
const error = select("#error");
let active = sessionStorage.getItem("workspace");
let statusByName = {};
let pending = false;
const entries = select("#entries");
const dialog = select("dialog");
let folder = null;
let listing;

async function browse(path = "") {
    listing?.abort();
    const request = new AbortController();
    listing = request;
    const query = new URLSearchParams({board: active, path});
    entries.textContent = "Loading…";
    try {
        const response = await fetch("/api/files?" + query, {signal: request.signal});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error.message);
        folder = data;
        select("#folder").textContent = data.breadcrumbs.at(-1).name;
        select("#up").disabled = !data.parent;
        entries.replaceChildren();
        for (const item of data.entries) {
            const button = document.createElement("button");
            button.textContent = item.name;
            if (item.directory) button.className = "folder";
            button.onclick = () => item.directory ? browse(item.path) : preview(item);
            entries.append(button);
        }
        if (!data.entries.length) entries.textContent = "Empty folder";
        if (data.truncated) entries.append("Showing the first 2,000 entries.");
    } catch (err) {
        if (request.signal.aborted) return;
        if (path) return browse();
        entries.textContent = err.message;
    }
}

select("#up").onclick = () => browse(folder.parent);
select("#reload").onclick = () => browse(folder?.path);
select("#close").onclick = () => dialog.close();
let deck;
dialog.onclose = () => {
    deck?.destroy();
    deck = null;
    select("#preview").replaceChildren();
};

async function preview(item) {
    const content = document.createElement("div");
    select("#preview").replaceChildren(content);
    select("#filename").textContent = item.name;
    dialog.showModal();
    const query = new URLSearchParams({board: active, path: item.path});
    const url = "/api/file-preview?" + query;
    if (item.kind === "powerpoint") {
        const header = document.createElement("div");
        content.className = "deck";
        content.append(header);
        deck = ChalkboardPowerPoint.mount(content, header, url, number => deck.show(number));
        deck.show(1);
        return;
    }
    if (/\.(xlsx|docx)$/i.test(item.name)) {
        const kind = /\.xlsx$/i.test(item.name) ? "excel" : "word";
        ChalkboardOffice.mount(content, document.createElement("div"), kind, {
            activeSheet: 0,
            async fetchSheet(sheet) {
                const response = await fetch(url + "&sheet=" + sheet);
                const data = await response.json();
                if (!response.ok) throw new Error(data.error.message);
                return data;
            },
            onSheet() {}, onLoad() {}
        });
        return;
    }
    const video = /\.(mp4|mov|m4v|webm)$/i.test(item.name);
    if (video || /\.(png|jpe?g|gif|webp|bmp)$/i.test(item.name)) {
        const media = document.createElement(video ? "video" : "img");
        if (video) media.controls = true;
        else media.alt = item.name;
        media.onerror = () => content.textContent = "Preview unavailable.";
        media.src = url;
        content.append(media);
        return;
    }
    content.textContent = "Loading…";
    try {
        const response = await fetch(url);
        if (!response.ok) throw new Error((await response.json()).error.message);
        const text = document.createElement("pre");
        text.textContent = await response.text();
        content.replaceChildren(text);
    } catch (err) {
        content.textContent = err.message;
    }
}

function render() {
    const status = statusByName[active];
    const running = status?.state === "Running";
    select("#run").disabled = select("#reset").disabled = pending || !status || running;
    select("#state").textContent = status?.state || "Connecting…";
    if (status?.state === "Done") {
        select("#state").textContent = status.board + " · " + status.count + " nodes";
    }
    select("#reply").textContent = status?.reply || "";
    select("#reply").classList.toggle("failed", status?.state === "Failed");
    if (!status) return;

    const key = JSON.stringify([active, status.generation, status.state]);
    if (viewer.dataset.key === key) return;
    viewer.dataset.key = key;
    const generation = JSON.stringify([active, status.generation]);
    if (entries.dataset.generation !== generation) {
        entries.dataset.generation = generation;
        dialog.close();
        browse();
    } else if (!running) {
        browse(folder?.path);
    }
    if (running || status.state === "Ready") {
        viewer.textContent = running ? "Waiting for the agent…" : "Run the agent to view this board.";
        return;
    }
    const frame = document.createElement("iframe");
    frame.title = active;
    frame.src = "/?board=" + encodeURIComponent(active);
    viewer.replaceChildren(frame);
}

function activate(name) {
    active = name;
    sessionStorage.setItem("workspace", name);
    for (const tab of select("nav").children) {
        tab.setAttribute("aria-pressed", tab.textContent === active);
    }
    const status = statusByName[name];
    promptBox.value = sessionStorage.getItem(name + ".prompt") ?? status?.prompt ?? "";
    model.value = sessionStorage.getItem(name + ".model") ?? status?.model ?? "gpt-6-luna";
    error.textContent = "";
    render();
}

promptBox.oninput = () => sessionStorage.setItem(active + ".prompt", promptBox.value);
model.oninput = () => sessionStorage.setItem(active + ".model", model.value);
render();

async function refresh() {
    const response = await fetch("/status", {cache: "no-store"});
    if (!response.ok) throw new Error("Cannot read workspace status.");
    const firstLoad = !select("nav").children.length;
    statusByName = await response.json();
    if (firstLoad) {
        const names = Object.keys(statusByName);
        for (const name of names) {
            const tab = document.createElement("button");
            tab.textContent = name;
            tab.onclick = () => activate(name);
            select("nav").append(tab);
        }
        activate(names.includes(active) ? active : names[0]);
    } else render();
}

async function poll() {
    try {
        if (!pending) await refresh();
    } catch (err) {
        select("#state").textContent = "Reconnecting…";
    }
    setTimeout(poll, 1500);
}

async function submit(path) {
    const name = active;
    pending = true;
    error.textContent = "";
    render();
    try {
        const response = await fetch(path, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({name, prompt: promptBox.value.trim(), model: model.value.trim()})
        });
        const result = await response.json();
        if (result.error || !response.ok) throw new Error(result.error || response.statusText);
        if (path === "/run") viewer.dataset.key = "";
        await refresh();
    } catch (err) {
        error.textContent = name + " · " + err.message;
    } finally {
        pending = false;
        render();
    }
}

select("form").onsubmit = event => {
    event.preventDefault();
    submit("/run");
};
select("#reset").onclick = () => {
    if (confirm("Replace all files and the board in " + active + " with a fresh copy?")) submit("/reset");
};
poll();
