const player = document.getElementById("player");
const videoFile = document.getElementById("videoFile");
const musicFile = document.getElementById("music");
const seek = document.getElementById("seek");
const filter = document.getElementById("filter");

let splitPoints = [];

videoFile.onchange = () => {
  const file = videoFile.files[0];
  if (!file) return;

  player.src = URL.createObjectURL(file);
};

filter.onchange = () => {
  const effects = {
    none: "none",
    bright: "brightness(1.3)",
    bw: "grayscale(1)",
    vintage: "sepia(.6)"
  };

  player.style.filter = effects[filter.value];
};

player.onloadedmetadata = () => {
  seek.max = player.duration;
  document.getElementById("end").value =
    player.duration.toFixed(1);
};

player.ontimeupdate = () => {
  seek.value = player.currentTime;
};

seek.oninput = () => {
  player.currentTime = Number(seek.value);
};

document.getElementById("split").onclick = () => {
  if (!player.src) {
    alert("Select a video first");
    return;
  }

  splitPoints.push(player.currentTime.toFixed(2));
  document.getElementById("splitInfo").innerText =
    "Marked points: " + splitPoints.join(", ") + " seconds";
};

document.getElementById("export").onclick = async () => {
  if (!videoFile.files.length) {
    alert("Please select a video");
    return;
  }

  const data = new FormData();

  data.append("video", videoFile.files[0]);
  data.append("filter", filter.value);
  data.append("ratio", document.getElementById("ratio").value);
  data.append("start", document.getElementById("start").value);
  data.append("end", document.getElementById("end").value);
  data.append("overlay", document.getElementById("overlay").value);

  if (musicFile.files.length) {
    data.append("music", musicFile.files[0]);
  }

  const status = document.getElementById("status");
  const button = document.getElementById("export");

  button.disabled = true;
  status.innerText = "Exporting... Please wait.";

  try {
    const response = await fetch("/export", {
      method: "POST",
      body: data
    });

    if (!response.ok) {
      status.innerText = await response.text();
      return;
    }

    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");

    a.href = url;
    a.download = "AI_Video_Studio.mp4";
    a.click();

    setTimeout(() => URL.revokeObjectURL(url), 30000);
    status.innerText = "Export completed!";
  } catch (error) {
    status.innerText = "Error: " + error.message;
  } finally {
    button.disabled = false;
  }
};
