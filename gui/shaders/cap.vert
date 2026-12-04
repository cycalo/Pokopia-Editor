// Look inside: a lid at the cut height over the whole zone; the fragment shader keeps it only where the cut goes
// through solid blocks.
layout(location = 0) out vec3 v_pos;

void main() {
    int k = ORDER[REVERSED[2] + gl_VertexIndex];
    float a = (k == 1 || k == 2) ? 1.0 : 0.0;
    float b = (k >= 2) ? 1.0 : 0.0;
    v_pos = vec3(a * f.extra.z, f.groundCol.w, b * f.extra.w);
    gl_Position = f.viewProj * vec4(v_pos, 1.0);
}
