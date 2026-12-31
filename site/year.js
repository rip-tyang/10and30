(() => {
  "use strict";

  const yearSelect = document.getElementById("collection-year");
  const styleSelect = document.getElementById("collection-style");
  const title = document.getElementById("year-title");
  const gallery = document.getElementById("collection-gallery");
  const status = document.getElementById("collection-status");
  const exportStatus = document.getElementById("export-status");
  const download = document.getElementById("download-poster");
  const downloadLabel = document.getElementById("download-label");
  const currentYear = String(new Date().getFullYear());
  const monthNames = new Intl.DateTimeFormat("en", { month: "long", timeZone: "UTC" });

  let manifest;
  let months;
  let visibleTiles = [];
  let exporting = false;

  function monthName(ym) {
    return monthNames.format(new Date(`${ym}-01T00:00:00Z`));
  }

  function updateDownload() {
    download.disabled = exporting || visibleTiles.length === 0;
    downloadLabel.textContent = exporting ? "Preparing poster…" : "Download poster";
  }

  function renderCollection() {
    const year = yearSelect.value;
    const style = manifest.styles.find(({ id }) => id === styleSelect.value);
    title.textContent = year;
    document.title = `${year} Year Collection · 10and30`;
    visibleTiles = style ? months.filter(([ym, entry]) =>
      ym.startsWith(`${year}-`) && entry.styles.includes(style.id)
    ).map(([ym, entry]) => ({
      month: monthName(ym),
      path: `tiles/${style.id}/${ym}.webp`,
      color: entry.color,
    })) : [];

    gallery.replaceChildren();
    const fragment = document.createDocumentFragment();
    for (const [index, tile] of visibleTiles.entries()) {
      const link = document.createElement("a");
      link.className = "year-tile";
      link.href = tile.path;

      const image = new Image(1024, 1024);
      image.alt = "";
      image.decoding = "async";
      if (index >= 3) image.loading = "lazy";
      image.style.backgroundColor = tile.color;
      image.src = tile.path;

      const caption = document.createElement("span");
      caption.textContent = tile.month;
      link.append(image, caption);
      fragment.append(link);
    }
    gallery.append(fragment);
    if (visibleTiles.length) {
      status.textContent = `${visibleTiles.length} of 12 months available`;
    } else {
      status.textContent = `No artwork has been published for ${year} yet.`;
    }
    if (!exporting) exportStatus.textContent = "";
    updateDownload();

    const url = new URL(window.location.href);
    url.searchParams.set("year", year);
    if (style) url.searchParams.set("style", style.id);
    else url.searchParams.delete("style");
    history.replaceState(null, "", url);
  }

  function selectStyles(preferred) {
    const year = yearSelect.value;
    const available = new Set(months
      .filter(([ym]) => ym.startsWith(`${year}-`))
      .flatMap(([, entry]) => entry.styles));
    const styles = manifest.styles.filter(({ id }) => available.has(id));
    styleSelect.replaceChildren(...styles.map(({ label, id }) => new Option(label, id)));
    styleSelect.disabled = styles.length === 0;
    if (styles.some(({ id }) => id === preferred)) {
      styleSelect.value = preferred;
    } else if (styles.some(({ id }) => id === manifest.defaultStyle)) {
      styleSelect.value = manifest.defaultStyle;
    }
    renderCollection();
  }

  async function createPoster(tiles, year, styleLabel) {
    const images = await Promise.all(tiles.map(async ({ path }) => {
      const image = new Image();
      image.src = path;
      await image.decode();
      return image;
    }));

    const size = 1024;
    const columns = Math.min(3, tiles.length);
    const rows = Math.ceil(tiles.length / columns);
    const margin = 96;
    const header = 270;
    const columnGap = 36;
    const rowGap = 96;
    const footer = 170;
    const canvas = document.createElement("canvas");
    canvas.width = 2 * margin + columns * size + (columns - 1) * columnGap;
    canvas.height = header + rows * size + (rows - 1) * rowGap + footer;

    const context = canvas.getContext("2d", { alpha: false });
    if (!context) throw new Error("Canvas is unavailable");
    const theme = getComputedStyle(document.documentElement);
    const serif = theme.getPropertyValue("--font-serif").trim();
    const mono = theme.getPropertyValue("--font-mono").trim();
    context.fillStyle = theme.getPropertyValue("--bg").trim();
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.fillStyle = theme.getPropertyValue("--ink").trim();
    context.textAlign = "center";
    context.font = `112px ${serif}`;
    context.fillText(year, canvas.width / 2, 157);
    context.font = `32px ${serif}`;
    context.fillText(styleLabel, canvas.width / 2, 215, canvas.width - 2 * margin);

    context.textAlign = "left";
    context.font = `30px ${mono}`;
    for (const [index, tile] of tiles.entries()) {
      const x = margin + (index % columns) * (size + columnGap);
      const y = header + Math.floor(index / columns) * (size + rowGap);
      context.drawImage(images[index], x, y, size, size);
      context.fillText(tile.month, x, y + size + 47);
    }

    context.textAlign = "center";
    context.font = `26px ${serif}`;
    context.fillText("10and30.xyz", canvas.width / 2, canvas.height - 52);
    return new Promise((resolve, reject) => {
      canvas.toBlob((blob) => {
        if (blob) resolve(blob);
        else reject(new Error("Canvas could not encode the poster"));
      }, "image/png");
    });
  }

  download.addEventListener("click", async () => {
    if (exporting || !visibleTiles.length) return;
    const year = yearSelect.value;
    const { value: style } = styleSelect;
    const styleLabel = styleSelect.selectedOptions[0].textContent;
    exporting = true;
    exportStatus.textContent = "Preparing high-resolution PNG…";
    updateDownload();
    try {
      const blob = await createPoster(visibleTiles, year, styleLabel);
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `10and30-${year}-${style}.png`;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(link.href), 30000);
      exportStatus.textContent = `${year} poster is ready to save.`;
    } catch (error) {
      console.error(error);
      exportStatus.textContent = "The poster could not be downloaded. Please try again.";
    } finally {
      exporting = false;
      updateDownload();
    }
  });

  async function init() {
    const response = await fetch("manifest.json", { cache: "no-cache" });
    if (!response.ok) throw new Error(`Failed to load manifest.json (${response.status})`);
    manifest = await response.json();
    months = Object.entries(manifest.months || {})
      .filter(([ym]) => /^\d{4}-(0[1-9]|1[0-2])$/.test(ym))
      .sort(([left], [right]) => left.localeCompare(right));
    const years = Array.from(new Set([
      currentYear,
      ...months.map(([ym]) => ym.slice(0, 4)).filter((year) => year <= currentYear),
    ])).sort().reverse();
    const params = new URLSearchParams(window.location.search);
    const requestedYear = params.get("year");
    yearSelect.replaceChildren(...years.map((year) => new Option(year, year)));
    yearSelect.value = years.includes(requestedYear) ? requestedYear : currentYear;
    yearSelect.disabled = false;
    yearSelect.addEventListener("change", () => selectStyles(styleSelect.value));
    styleSelect.addEventListener("change", renderCollection);
    selectStyles(params.get("style"));
  }

  init().catch((error) => {
    console.error(error);
    status.textContent = "The collection could not be loaded. Refresh to try again.";
  });
})();
