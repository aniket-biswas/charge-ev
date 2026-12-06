"""
CHARGE — FastAPI backend with WebSocket streaming
"""

import asyncio
import json
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from simulation import CHARGESimulation

app = FastAPI(title="CHARGE EV Simulation")

# ── Serve frontend ────────────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def root():
    return FileResponse("static/index.html")

# ── WebSocket simulation stream ───────────────────────────────────────────────
@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    sim = CHARGESimulation(kappa=2.0, router='dijkstra')
    running = True
    speed = 1          # steps per tick (1 = real-time, 5 = 5× speed)
    dt_sleep = 0.1     # 100 ms per step

    try:
        async def recv_loop():
            nonlocal running, speed, sim
            while True:
                try:
                    msg = await asyncio.wait_for(ws.receive_text(), timeout=0.01)
                    data = json.loads(msg)

                    if data.get('action') == 'reset':
                        kappa  = float(data.get('kappa', sim.kappa))
                        router = data.get('router', sim.router)
                        sim.reset(kappa=kappa, router=router)

                    elif data.get('action') == 'set_kappa':
                        sim.kappa = float(data['value'])

                    elif data.get('action') == 'set_router':
                        sim.router = data['value']

                    elif data.get('action') == 'inject_fault':
                        sim.fault_time = sim.t  # fault now

                    elif data.get('action') == 'set_speed':
                        speed = int(data.get('value', 1))

                    elif data.get('action') == 'pause':
                        running = False

                    elif data.get('action') == 'resume':
                        running = True

                except asyncio.TimeoutError:
                    pass

        recv_task = asyncio.create_task(recv_loop())

        while True:
            if running and sim.t < 700.0:
                for _ in range(speed):
                    state = sim.step()
                await ws.send_text(json.dumps(state))
            elif sim.t >= 700.0:
                # loop: reset and replay
                sim.reset()
            await asyncio.sleep(dt_sleep)

    except WebSocketDisconnect:
        pass
    finally:
        recv_task.cancel()
