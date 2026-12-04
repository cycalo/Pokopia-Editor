// Game models seen from the sun, for the shadow map (the light detail level).
layout(location = 0) in vec3 a_pos;
layout(location = 1) in vec4 a_normal;
layout(location = 2) in vec2 a_uv;
layout(location = 3) in uint a_layer;
layout(location = 4) in vec3 i_base;
layout(location = 5) in vec2 i_turn;
layout(location = 6) in vec4 i_tint;

void main() {
    vec3 p = i_base + vec3(a_pos.x * i_turn.x - a_pos.z * i_turn.y, a_pos.y, a_pos.x * i_turn.y + a_pos.z * i_turn.x);
    gl_Position = f.lightViewProj * vec4(p, 1.0);
    if (i_base.y > f.groundCol.w - 0.5)
        gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}
