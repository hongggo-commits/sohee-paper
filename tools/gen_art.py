"""소희 문제지 그림 자동 생성 + 깃허브 올리기 (내 PC의 ComfyUI에 주문 넣기) - 마블 작업의 gen.py와 같은 방식.

사용: run_test.bat (시험 3장) / run_all.bat (전체)
  --test             사과·토끼·자전거 3장만
  --only=사과,토끼     그 그림만 뽑기
준비: ComfyUI를 켜 두기. 같은 폴더의 workflow_api.json(마블 작업과 같은 Krea-2 설정)을 그대로 씀.
결과: 그림/낱말/사과.png, 그림/캐릭터/캐릭터_1.png, 그림/색칠/숲속친구.png
다시 뽑고 싶은 그림은 그 파일을 지우고 다시 실행하면 됨. 중간에 꺼도 이어서 함.
"""
import json, os, random, shutil, sys, time, urllib.parse, urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
PORTS = [8000, 8188]
PLACEHOLDER = "__PROMPT__"
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "그림")


def say(*a):
    print(*a, flush=True)


def http(url, data=None, timeout=30):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def find_server():
    for host in ("127.0.0.1", "localhost"):
        for p in PORTS:
            try:
                http(f"http://{host}:{p}/system_stats", timeout=3)
                return f"http://{host}:{p}"
            except Exception:
                pass
    return None


def load_workflow():
    path = os.path.join(HERE, "workflow_api.json")
    if not os.path.exists(path):
        say("\n[멈춤] workflow_api.json 이 없어요. 마블 그림 폴더(MarvelArt)의 workflow_api.json 을 이 폴더에 복사해 주세요.")
        sys.exit(1)
    wf = json.load(open(path, encoding="utf-8"))
    slots, seeds = [], []
    for nid, node in wf.items():
        for k, v in node.get("inputs", {}).items():
            if isinstance(v, str) and PLACEHOLDER in v:
                slots.append((nid, k))
            if k in ("seed", "noise_seed") and isinstance(v, int):
                seeds.append((nid, k))
    if not slots:
        say("\n[멈춤] workflow_api.json 안에서 __PROMPT__ 를 못 찾았어요.")
        sys.exit(1)
    return wf, slots, seeds


def to_line_art(path):
    """흑백 프린터용: 회색조로 바꾸고 흐린 회색은 흰색, 진한 선은 검정으로 정리. PIL이 없으면 건너뜀."""
    try:
        from PIL import Image
    except Exception:
        return False
    im = Image.open(path).convert("L")
    lo, hi = 90, 190
    im = im.point(lambda v: 0 if v <= lo else 255 if v >= hi else int((v - lo) * 255 / (hi - lo)))
    im.save(path)
    return True


def trimmed(im, margin=0.05):
    """그림 둘레의 빈 여백을 잘라 내고 정사각형으로 맞춤(문제지에 작게 넣어도 크게 보이게)."""
    from PIL import Image
    box = im.point(lambda v: 255 if v < 128 else 0).getbbox()
    if not box:
        return None
    c = im.crop(box)
    side = int(max(c.size) * (1 + margin * 2))
    out = Image.new("L", (side, side), 255)
    out.paste(c, ((side - c.width) // 2, (side - c.height) // 2))
    return out


def redo_once(doc):
    """다시 뽑기로 한 그림: 예전 파일을 그림/_이전 으로 한 번만 옮김."""
    r = doc.get("redo_once")
    if not r:
        return
    mark = os.path.join(OUT, f"_redo_{r['id']}.txt")
    if os.path.exists(mark):
        return
    old = os.path.join(OUT, "_이전")
    os.makedirs(old, exist_ok=True)
    moved = []
    for name in r["names"]:
        p = os.path.join(OUT, "낱말", name + ".png")
        if os.path.exists(p):
            shutil.move(p, os.path.join(old, f"{name}_{int(time.time())}.png"))
            moved.append(name)
    open(mark, "w", encoding="utf-8").write(",".join(moved))
    if moved:
        say("다시 뽑을 그림을 '그림/_이전' 으로 옮겼어요: " + ", ".join(moved))


def finish(doc):
    """문제지 프로그램용 마무리: 낱말 그림 여백 정리, 캐릭터 네 자세 자르기, 그림 목록(목록.js) 쓰기."""
    try:
        from PIL import Image
        pil = True
    except Exception:
        pil = False
    wdir, cdir = os.path.join(OUT, "낱말"), os.path.join(OUT, "캐릭터")
    if pil and os.path.isdir(wdir):
        for f in os.listdir(wdir):
            if f.lower().endswith(".png"):
                p = os.path.join(wdir, f)
                im = Image.open(p).convert("L")
                t = trimmed(im)
                if t and abs(t.width - im.width) > im.width * 0.02:
                    t.save(p)
    src = os.path.join(cdir, f"캐릭터_{doc.get('character_pick', 1)}.png")
    if pil and os.path.exists(src):
        im = Image.open(src).convert("L")
        w, h = im.size
        for name, box in zip(["인사", "연필", "만세", "최고"],
                             [(0, 0, w // 2, h // 2), (w // 2, 0, w, h // 2), (0, h // 2, w // 2, h), (w // 2, h // 2, w, h)]):
            t = trimmed(im.crop(box), 0.03)
            if t:
                t.save(os.path.join(cdir, name + ".png"))
    lists = {"계절": {}}
    for g in doc["groups"]:
        for it in g["items"]:
            if g["dir"] == "색칠" and len(it) > 2:
                lists["계절"][it[0]] = it[2]   # 이 달에만 나오는 색칠 그림
    for d in ("낱말", "색칠", "캐릭터"):
        p = os.path.join(OUT, d)
        lists[d] = sorted(f[:-4] for f in os.listdir(p) if f.lower().endswith(".png")) if os.path.isdir(p) else []
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "목록.js"), "w", encoding="utf-8").write(
        "window.ART=" + json.dumps(lists, ensure_ascii=False) + ";\n")
    say(f"그림 목록 정리: 낱말 {len(lists['낱말'])}장, 색칠 {len(lists['색칠'])}장, 캐릭터 {len(lists['캐릭터'])}장")


def run_one(server, wf, slots, seeds, prompt, dest, size=None):
    w = json.loads(json.dumps(wf))
    if size:
        for node in w.values():
            if node.get("class_type") == "EmptyLatentImage":
                node["inputs"]["width"], node["inputs"]["height"] = int(size[0]), int(size[1])
    for nid, k in slots:
        w[nid]["inputs"][k] = w[nid]["inputs"][k].replace(PLACEHOLDER, prompt)
    for nid, k in seeds:
        w[nid]["inputs"][k] = random.randint(1, 2**48)
    pid = json.loads(http(f"{server}/prompt", {"prompt": w, "client_id": str(uuid.uuid4())}))["prompt_id"]
    t0 = time.time()
    while True:
        time.sleep(1)
        h = json.loads(http(f"{server}/history/{pid}"))
        if pid in h:
            st = h[pid].get("status", {})
            if st.get("status_str") == "error":
                raise RuntimeError("ComfyUI 오류: " + json.dumps(st.get("messages", ""), ensure_ascii=False)[:300])
            for out in h[pid].get("outputs", {}).values():
                for im in out.get("images", []):
                    q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im.get("subfolder", ""),
                                                "type": im.get("type", "output")})
                    data = http(f"{server}/view?{q}", timeout=60)
                    tmp = dest + ".part"
                    open(tmp, "wb").write(data)
                    os.replace(tmp, dest)
                    return time.time() - t0
            if st.get("completed"):
                raise RuntimeError("그림이 나오지 않았어요")
        if time.time() - t0 > 900:
            raise RuntimeError("15분이 지나도 끝나지 않았어요")


def sync():
    """시작 전에 깃허브의 최신 프로그램·그림 목록을 받아 옴(Git이 없으면 건너뜀)."""
    import subprocess
    try:
        r = subprocess.run(["git", "-C", ROOT, "pull", "--rebase", "--autostash", "origin", "main"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        say("[깃허브] 최신 내용 받기 " + ("완료" if r.returncode == 0 else "실패(그대로 진행): " + (r.stderr or "")[-200:]))
    except FileNotFoundError:
        pass


def main():
    sync()
    only = None
    for a in sys.argv[1:]:
        if a == "--test":   # 시험 뽑기: 화풍 확인용 3장
            only = {"사과", "토끼", "자전거"}
        if a.startswith("--only="):
            only = {x.strip() for x in a.split("=", 1)[1].split(",") if x.strip()}
    doc = json.load(open(os.path.join(HERE, "jobs_worksheet.json"), encoding="utf-8"))
    redo_once(doc)
    jobs = []
    for g in doc["groups"]:
        for it in g["items"]:
            name, subject = it[0], it[1]
            if only and name not in only:
                continue
            for n in range(1, g.get("count", 1) + 1):
                fname = f"{name}_{n}.png" if g.get("count", 1) > 1 else f"{name}.png"
                jobs.append({"label": f"{g['dir']} {fname[:-4]}", "dest": os.path.join(OUT, g["dir"], fname),
                             "prompt": g["template"].replace("{X}", subject), "size": g.get("size")})
    todo = [j for j in jobs if not os.path.exists(j["dest"])]
    say(f"하루 문제지 그림 만들기 — 전체 {len(jobs)}장 중 남은 것 {len(todo)}장")
    if not todo:
        finish(doc)
        say("모두 끝났어요. '그림' 폴더를 확인해 주세요. (다시 뽑을 그림은 파일을 지우고 다시 실행)")
        return
    wf, slots, seeds = load_workflow()
    server = find_server()
    if not server:
        say("\n[멈춤] ComfyUI를 찾지 못했어요. ComfyUI를 켜고 첫 화면이 나온 뒤 다시 실행해 주세요.")
        say("(그림을 새로 뽑지 않고 깃허브에만 올리려면 '올리기만.bat'을 실행하세요.)")
        sys.exit(1)
    say(f"ComfyUI 연결: {server}\n중간에 멈추려면 이 창을 닫으면 돼요. 다시 실행하면 이어서 합니다.\n")
    times, fails, cleaned = [], 0, True
    for i, j in enumerate(todo, 1):
        os.makedirs(os.path.dirname(j["dest"]), exist_ok=True)
        try:
            sec = run_one(server, wf, slots, seeds, j["prompt"], j["dest"], j["size"])
            cleaned = to_line_art(j["dest"]) and cleaned
            times.append(sec)
            left = (len(todo) - i) * sum(times[-10:]) / len(times[-10:])
            say(f"[{i}/{len(todo)}] {j['label']} — {sec:.0f}초 (남은 시간 약 {int(left // 60)}분)")
        except Exception as e:
            fails += 1
            say(f"[{i}/{len(todo)}] {j['label']} — 실패: {e}")
            if find_server() is None:
                say("\n[멈춤] ComfyUI 연결이 끊겼어요. 다시 켠 뒤 이 파일을 다시 실행하면 이어서 해요.")
                break
    finish(doc)
    say("\n끝! '그림' 폴더를 확인해 주세요." + (f" 실패 {fails}장은 다시 실행하면 다시 시도해요." if fails else ""))
    if not cleaned:
        say("(참고: 흑백 정리 기능을 쓸 수 없어 원본 그대로 저장했어요.)")


def publish():
    """그림과 프로그램 변경을 깃허브에 올림(맥에서는 새로고침만 하면 반영)."""
    import subprocess
    def git(*a):
        return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        if git("rev-parse", "--is-inside-work-tree").returncode != 0:
            say("\n[깃허브] 이 폴더가 깃 저장소가 아니라서 올리지 못했어요.")
            return
    except FileNotFoundError:
        say("\n[깃허브] Git이 설치되어 있지 않아 올리지 못했어요. Git을 설치한 뒤 다시 실행해 주세요.")
        return
    git("add", "-A")
    if git("diff", "--cached", "--quiet").returncode == 0:
        say("\n[깃허브] 바뀐 것이 없어 올릴 것이 없어요.")
    else:
        c = git("commit", "-m", "그림 업데이트")
        if c.returncode != 0:
            say("\n[깃허브] 저장(commit)에 실패했어요:\n" + (c.stderr or c.stdout)[-500:])
            return
    say("\n[깃허브] 올리는 중...")
    p = git("pull", "--rebase", "origin", "main")
    if p.returncode != 0:
        git("rebase", "--abort")
        say("[깃허브] 최신 내용을 받아 오지 못했어요:\n" + (p.stderr or p.stdout)[-500:])
        return
    u = git("push", "origin", "HEAD:main")
    if u.returncode != 0:
        say("[깃허브] 올리기에 실패했어요:\n" + (u.stderr or u.stdout)[-500:])
        return
    say("[깃허브] 올리기 완료! 1~2분 뒤 맥에서 새로고침하면 반영돼요.")


if __name__ == "__main__":
    try:
        main()
        if "--no-push" not in sys.argv:
            publish()
    except KeyboardInterrupt:
        say("\n멈췄어요. 다시 실행하면 이어서 합니다.")
