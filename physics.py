import math
import time

# Настраиваемые параметры физической модели
PARAMS = {
    'mass': 1.2,        # Масса дрона (кг)
    'max_thrust': 24.0, # Максимальная тяга (Н)
    'drag': 0.8,        # Сопротивление воздуха
    'max_angle': 0.55,  # Макс. угол наклона (рад)
}

GRAVITY = 9.81


def create_initial_state() -> dict:
    return {
        'armed': False,
        'mode': 'STABILIZE',
        'battery': 100.0,
        'x': 0.0, 'y': 0.0, 'z': 0.0,
        'vx': 0.0, 'vy': 0.0, 'vz': 0.0,
        'roll': 0.0, 'pitch': 0.0, 'yaw': 0.0,
        'cmd_roll': 0.0, 'cmd_pitch': 0.0, 'cmd_yaw': 0.0, 'cmd_throttle': 0.0,
        'last_time': time.time(),
    }


def step_physics(state: dict) -> float:
    now = time.time()
    dt = min(now - state['last_time'], 0.05)
    state['last_time'] = now

    mass = PARAMS['mass']
    max_thrust = PARAMS['max_thrust']
    drag = PARAMS['drag']
    max_angle = PARAMS['max_angle']

    if not state['armed'] or state['battery'] <= 0:
        if state['z'] > 0:
            state['vz'] -= GRAVITY * dt
            state['z'] += state['vz'] * dt
            if state['z'] <= 0:
                state['z'] = 0.0
                state['vz'] = 0.0
                state['vx'] = 0.0
                state['vy'] = 0.0
        state['roll'] *= 0.85
        state['pitch'] *= 0.85
        return now

    state['battery'] = max(0.0, state['battery'] - (0.02 + state['cmd_throttle'] * 0.08) * dt)

    target_roll = state['cmd_roll'] * max_angle
    target_pitch = state['cmd_pitch'] * max_angle
    thrust = state['cmd_throttle'] * max_thrust

    if state['mode'] == 'HOLD':
        thrust = (mass * GRAVITY) - state['vz'] * 8.0
        target_roll = -state['vx'] * 0.15
        target_pitch = state['vy'] * 0.15

    elif state['mode'] == 'RTL':
        dist = math.hypot(state['x'], state['y'])
        if dist > 0.3:
            target_alt = 3.0
            thrust = mass * GRAVITY + (target_alt - state['z']) * 5.0 - state['vz'] * 6.0
            vx_des = max(-3.0, min(3.0, -state['x'] * 0.8))
            vy_des = max(-3.0, min(3.0, -state['y'] * 0.8))
            cy, sy = math.cos(state['yaw']), math.sin(state['yaw'])
            vx_body = vx_des * cy + vy_des * sy
            vy_body = -vx_des * sy + vy_des * cy
            target_roll = max(-0.35, min(0.35, (vx_body - state['vx']) * 0.2))
            target_pitch = max(-0.35, min(0.35, -(vy_body - state['vy']) * 0.2))
        else:
            thrust = mass * GRAVITY - 1.5 - state['vz'] * 5.0
            target_roll, target_pitch = 0.0, 0.0
            if state['z'] <= 0.05:
                state['armed'] = False

    state['roll'] += (target_roll - state['roll']) * 8.0 * dt
    state['pitch'] += (target_pitch - state['pitch']) * 8.0 * dt
    state['yaw'] += state['cmd_yaw'] * 1.8 * dt

    cy, sy = math.cos(state['yaw']), math.sin(state['yaw'])
    acc_forward = -math.sin(state['pitch']) * thrust / mass
    acc_right = math.sin(state['roll']) * thrust / mass

    ax = (acc_right * cy - acc_forward * sy) - state['vx'] * drag
    ay = (acc_right * sy + acc_forward * cy) - state['vy'] * drag
    az = (math.cos(state['roll']) * math.cos(state['pitch']) * thrust / mass) - GRAVITY - state['vz'] * 0.4

    state['vx'] += ax * dt
    state['vy'] += ay * dt
    state['vz'] += az * dt

    state['x'] += state['vx'] * dt
    state['y'] += state['vy'] * dt
    state['z'] += state['vz'] * dt

    if state['z'] < 0.0:
        state['z'] = 0.0
        state['vz'] = max(0.0, state['vz'])
        state['vx'] *= 0.8
        state['vy'] *= 0.8

    return now

