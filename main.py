import math
from nicegui import ui
from physics import PARAMS, create_initial_state, step_physics

state = create_initial_state()
cam_mode = {'current': 'FREE'}  # FREE, CHASE, FPV
trail_points = []
last_trail_time = 0.0

ui.dark_mode().enable()

# --- ВЕРХНЯЯ ПАНЕЛЬ ---
with ui.header().classes('items-center justify-between bg-slate-900 border-b border-slate-700 px-6'):
    with ui.row().classes('items-center gap-3'):
        ui.icon('flight_takeoff', size='md', color='cyan')
        ui.label('DRONE SIMULATOR // FPV & TUNING').classes('text-lg font-bold tracking-wider text-cyan-400')

    with ui.row().classes('items-center gap-4'):
        mode_badge = ui.badge('MODE: STABILIZE', color='blue')
        arm_badge = ui.badge('DISARMED', color='grey')
        bat_label = ui.label('BAT: 100%').classes('font-mono text-green-400 font-bold')

# --- ОСНОВНАЯ ОБЛАСТЬ ---
with ui.row().classes('w-full h-[calc(100vh-80px)] no-wrap p-4 gap-4'):

    # 1. 3D-СЦЕНА
    with ui.card().classes('w-3/4 h-full p-0 overflow-hidden bg-slate-950 border border-slate-800 relative'):
        # Телеметрия HUD
        with ui.column().classes('absolute top-4 left-4 z-10 bg-slate-900/85 p-3 rounded border border-slate-700 pointer-events-none gap-1'):
            hud_alt = ui.label('ALT: 0.00 m | Vz: 0.0 m/s').classes('font-mono text-sm text-cyan-300')
            hud_spd = ui.label('SPD: 0.0 m/s | POS: (0.0, 0.0)').classes('font-mono text-sm text-emerald-300')
            hud_att = ui.label('R: 0° | P: 0° | Y: 0°').classes('font-mono text-xs text-slate-300')

        # Переключатель камер поверх 3D-окна
        with ui.row().classes('absolute top-4 right-4 z-10 bg-slate-900/90 p-1.5 rounded border border-slate-700 gap-1'):
            ui.toggle({'FREE': 'Свободная', 'CHASE': 'За дроном', 'FPV': 'FPV Кабина'}, value='FREE') \
                .bind_value(cam_mode, 'current').props('dense unelevated toggle-color=cyan')

        with ui.column().classes('absolute bottom-4 left-4 z-10 bg-slate-900/80 px-3 py-2 rounded border border-slate-700 pointer-events-none'):
            ui.label('Клавиатура: W/S — газ, A/D — поворот (Yaw), Стрелки — наклон (Roll/Pitch)').classes('text-xs text-slate-400')

        with ui.scene(width=1000, height=700, grid=(40, 40), background_color='#020617').classes('w-full h-full') as scene:
            # Площадка старта
            scene.cylinder(0.8, 0.8, 0.02).material('#1e293b')
            scene.box(0.15, 0.6, 0.03).move(x=-0.2).material('#f59e0b')
            scene.box(0.15, 0.6, 0.03).move(x=0.2).material('#f59e0b')
            scene.box(0.4, 0.12, 0.03).material('#f59e0b')

            # Ориентиры и ворота для FPV-полетов
            scene.box(1.5, 1.5, 4.0).move(x=6, y=6, z=2.0).material('#334155')
            scene.box(2.0, 2.0, 6.0).move(x=-7, y=8, z=3.0).material('#334155')
            # Арка / ворота по курсу вперед (ось +Y)
            scene.box(0.2, 0.2, 3.0).move(x=-1.5, y=10, z=1.5).material('#ef4444')
            scene.box(0.2, 0.2, 3.0).move(x=1.5, y=10, z=1.5).material('#ef4444')
            scene.box(3.2, 0.2, 0.2).move(x=0.0, y=10, z=3.0).material('#ef4444')

            with scene.group() as drone_model:
                scene.box(0.5, 0.7, 0.16).material('#06b6d4')
                scene.box(0.18, 0.18, 0.18).move(y=0.4).material('#ef4444')
                for x_pos, y_pos in [(-0.45, 0.45), (0.45, 0.45), (-0.45, -0.45), (0.45, -0.45)]:
                    scene.cylinder(0.22, 0.22, 0.04).move(x=x_pos, y=y_pos, z=0.08).material('#94a3b8')

    # 2. ПРАВАЯ ПАНЕЛЬ УПРАВЛЕНИЯ (с прокруткой, если экран небольшой)
    with ui.column().classes('w-1/4 h-full overflow-y-auto gap-3 pr-1'):

        with ui.card().classes('w-full bg-slate-900 border border-slate-800'):
            ui.label('УПРАВЛЕНИЕ ПОЛЕТОМ').classes('text-xs font-bold text-slate-400 mb-2')

            def toggle_arm():
                state['armed'] = not state['armed']
                if not state['armed']:
                    state['cmd_throttle'] = 0.0
                    thr_slider.set_value(0.0)

            arm_btn = ui.button('ARM MOTORS', on_click=toggle_arm, color='positive').classes('w-full font-bold')

            def set_mode(new_mode: str):
                state['mode'] = new_mode
                mode_badge.set_text(f'MODE: {new_mode}')

            with ui.row().classes('w-full gap-2 mt-2'):
                ui.button('STAB', on_click=lambda: set_mode('STABILIZE')).classes('flex-1')
                ui.button('HOLD', on_click=lambda: set_mode('HOLD')).classes('flex-1')
                ui.button('RTL', on_click=lambda: set_mode('RTL'), color='warning').classes('flex-1')

            def reset_sim():
                state.update(create_initial_state())
                thr_slider.set_value(0.0)
                for p in trail_points:
                    p.delete()
                trail_points.clear()

            ui.button('СБРОС НА СТАРТ', on_click=reset_sim, color='secondary').props('outline').classes('w-full mt-2')

        # Слайдер газа
        with ui.card().classes('w-full bg-slate-900 border border-slate-800'):
            ui.label('ГАЗ (THROTTLE)').classes('text-xs font-bold text-slate-400')
            thr_slider = ui.slider(min=0.0, max=1.0, step=0.01, value=0.0).bind_value(state, 'cmd_throttle')

        # Настройка параметров физики
        with ui.expansion('НАСТРОЙКИ ФИЗИКИ', icon='tune').classes('w-full bg-slate-900 border border-slate-800 rounded text-xs font-bold text-slate-300'):
            with ui.column().classes('w-full gap-1 pt-2'):
                ui.label('Масса дрона (кг)').classes('text-xs text-slate-400 font-normal')
                ui.slider(min=0.5, max=3.0, step=0.1).bind_value(PARAMS, 'mass').props('label-always dense')

                ui.label('Макс. тяга моторов (Н)').classes('text-xs text-slate-400 font-normal')
                ui.slider(min=10.0, max=50.0, step=1.0).bind_value(PARAMS, 'max_thrust').props('label-always dense')

                ui.label('Сопротивление воздуха').classes('text-xs text-slate-400 font-normal')
                ui.slider(min=0.1, max=2.5, step=0.1).bind_value(PARAMS, 'drag').props('label-always dense')

        # Виртуальный стик наклона
        with ui.card().classes('w-full bg-slate-900 border border-slate-800 items-center'):
            ui.label('СТИК НАКЛОНА (ROLL / PITCH)').classes('text-xs font-bold text-slate-400 self-start')
            ui.joystick(
                color='#06b6d4',
                size=100,
                on_move=lambda e: state.update({'cmd_roll': e.x, 'cmd_pitch': -e.y}),
                on_end=lambda _: state.update({'cmd_roll': 0.0, 'cmd_pitch': 0.0})
            ).classes('bg-slate-800 rounded-full border border-slate-700 mt-1')

# --- КЛАВИАТУРА ---
def handle_key(e):
    pressed = e.action.keydown
    val = 1.0 if pressed else 0.0
    if e.key == 'w' and pressed:
        state['cmd_throttle'] = min(1.0, state['cmd_throttle'] + 0.05)
        thr_slider.set_value(state['cmd_throttle'])
    elif e.key == 's' and pressed:
        state['cmd_throttle'] = max(0.0, state['cmd_throttle'] - 0.05)
        thr_slider.set_value(state['cmd_throttle'])
    elif e.key == 'a':
        state['cmd_yaw'] = val
    elif e.key == 'd':
        state['cmd_yaw'] = -val
    elif e.key == 'ArrowUp':
        state['cmd_pitch'] = -val
    elif e.key == 'ArrowDown':
        state['cmd_pitch'] = val
    elif e.key == 'ArrowLeft':
        state['cmd_roll'] = -val
    elif e.key == 'ArrowRight':
        state['cmd_roll'] = val

ui.keyboard(on_key=handle_key)

# --- ЦИКЛ ОТРИСОВКИ (60 FPS) ---
def update_loop():
    global last_trail_time
    now = step_physics(state)

    if state['armed']:
        arm_badge.set_text('ARMED')
        arm_badge.props('color=red')
        arm_btn.set_text('DISARM MOTORS')
        arm_btn.props('color=negative')
    else:
        arm_badge.set_text('DISARMED')
        arm_badge.props('color=grey')
        arm_btn.set_text('ARM MOTORS')
        arm_btn.props('color=positive')

    dz = state['z'] + 0.1
    drone_model.move(x=state['x'], y=state['y'], z=dz)
    drone_model.rotate(state['pitch'], state['roll'], state['yaw'])

    # Логика режимов камеры (Вектор «вперед» дрона в NiceGUI = ось +Y с учетом yaw)
    fwd_x = -math.sin(state['yaw'])
    fwd_y = math.cos(state['yaw'])

    if cam_mode['current'] == 'FPV':
        # Камера на носу дрона смотрит вперед по курсу и наклоняется по тангажу
        cam_x = state['x'] + fwd_x * 0.45
        cam_y = state['y'] + fwd_y * 0.45
        cam_z = dz + 0.08
        look_x = cam_x + fwd_x * 10.0
        look_y = cam_y + fwd_y * 10.0
        look_z = cam_z + math.sin(state['pitch']) * 10.0
        scene.move_camera(x=cam_x, y=cam_y, z=cam_z, look_at_x=look_x, look_at_y=look_y, look_at_z=look_z, duration=0)

    elif cam_mode['current'] == 'CHASE':
        # Камера летит позади и чуть выше дрона
        cam_x = state['x'] - fwd_x * 3.0
        cam_y = state['y'] - fwd_y * 3.0
        cam_z = dz + 1.2
        scene.move_camera(x=cam_x, y=cam_y, z=cam_z, look_at_x=state['x'], look_at_y=state['y'], look_at_z=dz, duration=0)

    # След траектории
    if state['z'] > 0.15 and (now - last_trail_time) > 0.25:
        last_trail_time = now
        with scene:
            dot = scene.sphere(0.05).move(x=state['x'], y=state['y'], z=dz).material('#22d3ee')
        trail_points.append(dot)
        if len(trail_points) > 120:
            trail_points.pop(0).delete()

    speed = math.hypot(state['vx'], state['vy'])
    bat_label.set_text(f"BAT: {state['battery']:.0f}%")
    hud_alt.set_text(f"ALT: {state['z']:.2f} m | Vz: {state['vz']:+.1f} m/s")
    hud_spd.set_text(f"SPD: {speed:.1f} m/s | POS: ({state['x']:.1f}, {state['y']:.1f})")
    hud_att.set_text(
        f"R: {math.degrees(state['roll']):.0f}° | "
        f"P: {math.degrees(state['pitch']):.0f}° | "
        f"Y: {math.degrees(state['yaw']):.0f}°"
    )

ui.timer(0.016, update_loop)
ui.run(title='NiceGUI FPV Drone Simulator', port=8080)
