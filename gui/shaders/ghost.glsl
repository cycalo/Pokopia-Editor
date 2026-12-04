// Fragment shader body of the edit previews (ghost.frag and ghostx.frag set XRAY before including it).
layout(location = 0) in vec3 v_local;
layout(location = 1) flat in vec3 v_size;
layout(location = 2) flat in vec4 v_fill;
layout(location = 3) flat in vec4 v_edge;
layout(location = 4) flat in vec3 v_normal;

layout(location = 0) out vec4 fragColor;

void main() {
    vec3 m = abs(v_normal);
    // distance to the face's edges in pixels, so the lines are equally thin near and far
    vec3 px = max(fwidth(v_local), vec3(1e-5));
    vec3 d = min(v_local, v_size - v_local) / px;
    float e = m.x > 0.5 ? min(d.y, d.z) : (m.y > 0.5 ? min(d.x, d.z) : min(d.x, d.y));
    // a bright line with a dark rim inside it, so edges show on light ground and dark rock alike
    float edged = step(0.004, v_edge.a);
    float core = (1.0 - smoothstep(1.0, 1.8, e)) * edged;
    float rim = (1.0 - smoothstep(1.8, 3.0, e)) * (1.0 - core) * edged;
    float shade = v_normal.y > 0.5 ? 1.0 : (v_normal.y < -0.5 ? 0.68 : (m.x > 0.5 ? 0.86 : 0.78));
    vec4 c = vec4(v_fill.rgb * shade, v_fill.a);
    c = mix(c, vec4(v_edge.rgb * 0.3, max(c.a, v_edge.a * 0.55)), rim);
    c = mix(c, v_edge, core);
    // parts hidden behind the island show faintly (XRAY), so a preview is never lost inside a hill
    c.a *= mix(1.0, 0.32, XRAY);
    if (c.a < 0.004)
        discard;
    fragColor = c;
}
