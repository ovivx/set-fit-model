import dearpygui.dearpygui as dpg
import math
import os
import copy

APP_W = 1700
APP_H = 980

state = {
    "selected_body": None,
    "selected_type": None,
    "selected_id": None,
    "selected_vertices": []
}

model = {
    "bodies": {}
}

view = {
    "yaw": math.radians(-18),
    "pitch": math.radians(-56.0),
    "zoom": 130.0,
    "pan_x": 760.0,
    "pan_y": 330.0,
    "perspective": True,
    "perspective_distance": 10.0,
}

interaction = {
    "mode": None,
    "last_mouse_pos": None,
}


def current_body():
    if state["selected_body"] is None:
        return None
    return model["bodies"].get(state["selected_body"])


def next_body_id():
    return max(model["bodies"].keys(), default=-1) + 1


def next_item_id(d):
    return max(d.keys(), default=-1) + 1


def clear_group(tag):
    if dpg.does_item_exist(tag):
        dpg.delete_item(tag, children_only=True)


def clamp(value, low, high):
    return max(low, min(high, value))


def rotate_point(x, y, z):
    cy = math.cos(view["yaw"])
    sy = math.sin(view["yaw"])
    cp = math.cos(view["pitch"])
    sp = math.sin(view["pitch"])

    # Yaw around Z axis
    x1 = x * cy - y * sy
    y1 = x * sy + y * cy
    z1 = z

    # Pitch around X axis
    x2 = x1
    y2 = y1 * cp - z1 * sp
    z2 = y1 * sp + z1 * cp

    return x2, y2, z2


def project_point(x, y, z):
    rx, ry, rz = rotate_point(x, y, z)

    scale = view["zoom"]
    if view.get("perspective", False):
        camera_distance = max(1.0, float(view.get("perspective_distance", 10.0)))
        denom = max(0.25, camera_distance - rz)
        scale *= camera_distance / denom

    sx = view["pan_x"] + rx * scale
    sy = view["pan_y"] - ry * scale
    return sx, sy, rz


def get_projected_vertices(body):
    projected = {}
    for vid, v in body["vertices"].items():
        projected[vid] = project_point(
            float(v.get("x", 0.0)),
            float(v.get("y", 0.0)),
            float(v.get("z", 0.0))
        )
    return projected


def sort_faces_by_depth(body, projected):
    ordered = []
    for fid, vids in body["faces"].items():
        if len(vids) < 3:
            continue
        depths = [projected[vid][2] for vid in vids if vid in projected]
        if not depths:
            continue
        ordered.append((sum(depths) / len(depths), fid, vids))
    ordered.sort()
    return ordered


def refresh_all():
    refresh_scene_tree()
    refresh_selection_panel()
    rebuild_workflow()
    render_background()


def refresh_view_controls():
    if dpg.does_item_exist("view_yaw_deg"):
        dpg.set_value("view_yaw_deg", math.degrees(view["yaw"]))
    if dpg.does_item_exist("view_pitch_deg"):
        dpg.set_value("view_pitch_deg", math.degrees(view["pitch"]))
    if dpg.does_item_exist("view_zoom"):
        dpg.set_value("view_zoom", view["zoom"])
    if dpg.does_item_exist("view_pan"):
        dpg.set_value("view_pan", [view["pan_x"], view["pan_y"]])
    if dpg.does_item_exist("view_perspective"):
        dpg.set_value("view_perspective", view.get("perspective", True))
    if dpg.does_item_exist("view_perspective_distance"):
        dpg.set_value("view_perspective_distance", view.get("perspective_distance", 10.0))


def apply_view_settings():
    yaw_deg = float(dpg.get_value("view_yaw_deg"))
    pitch_deg = float(dpg.get_value("view_pitch_deg"))
    zoom = max(10.0, float(dpg.get_value("view_zoom")))
    pan = dpg.get_value("view_pan")
    perspective = bool(dpg.get_value("view_perspective")) if dpg.does_item_exist("view_perspective") else True
    perspective_distance = max(1.0, float(dpg.get_value("view_perspective_distance"))) if dpg.does_item_exist("view_perspective_distance") else 10.0

    view["yaw"] = math.radians(yaw_deg)
    view["pitch"] = math.radians(clamp(pitch_deg, -89.0, 89.0))
    view["zoom"] = zoom
    view["pan_x"] = float(pan[0])
    view["pan_y"] = float(pan[1])
    view["perspective"] = perspective
    view["perspective_distance"] = perspective_distance
    refresh_all()


def reset_view():
    view["yaw"] = math.radians(-18.0)
    view["pitch"] = math.radians(-56.0)
    view["zoom"] = 130.0
    view["pan_x"] = 760.0
    view["pan_y"] = 330.0
    view["perspective"] = True
    view["perspective_distance"] = 10.0
    refresh_view_controls()
    refresh_all()


def set_selected_body(body_id):
    if body_id not in model["bodies"]:
        return
    state["selected_body"] = body_id
    state["selected_type"] = "body"
    state["selected_id"] = body_id
    state["selected_vertices"] = []
    refresh_all()


def set_selection(sel_type, sel_id):
    state["selected_type"] = sel_type
    state["selected_id"] = sel_id
    if sel_type != "vertex":
        state["selected_vertices"] = []
    refresh_all()


def toggle_vertex_selection(vid):
    body = current_body()
    if body is None or vid not in body["vertices"]:
        return

    if vid in state["selected_vertices"]:
        state["selected_vertices"].remove(vid)
    else:
        state["selected_vertices"].append(vid)

    state["selected_type"] = "vertex" if state["selected_vertices"] else None
    state["selected_id"] = state["selected_vertices"][-1] if state["selected_vertices"] else None
    refresh_all()


def clear_selection():
    state["selected_type"] = None
    state["selected_id"] = None
    state["selected_vertices"] = []
    refresh_all()


def load_vertex_properties():
    body = current_body()
    if body is None:
        dpg.set_value("vertex_prop_hint", "No body selected")
        dpg.set_value("vertex_prop_id", -1)
        dpg.set_value("vertex_prop_pos", [0.0, 0.0, 0.0])
        return

    if state["selected_type"] == "vertex" and len(state["selected_vertices"]) == 1:
        vid = state["selected_vertices"][0]
        if vid in body["vertices"]:
            v = body["vertices"][vid]
            dpg.set_value("vertex_prop_hint", "Editing selected vertex")
            dpg.set_value("vertex_prop_id", vid)
            dpg.set_value(
                "vertex_prop_pos",
                [float(v.get("x", 0.0)), float(v.get("y", 0.0)), float(v.get("z", 0.0))]
            )
            return

    dpg.set_value("vertex_prop_hint", "Select exactly one vertex to edit")
    dpg.set_value("vertex_prop_id", -1)
    dpg.set_value("vertex_prop_pos", [0.0, 0.0, 0.0])


def apply_vertex_position():
    body = current_body()
    if body is None:
        return

    vid = dpg.get_value("vertex_prop_id")
    pos = dpg.get_value("vertex_prop_pos")

    if vid not in body["vertices"]:
        return

    body["vertices"][vid]["x"] = float(pos[0])
    body["vertices"][vid]["y"] = float(pos[1])
    body["vertices"][vid]["z"] = float(pos[2])

    state["selected_type"] = "vertex"
    state["selected_id"] = vid
    state["selected_vertices"] = [vid]
    refresh_all()


def apply_body_volume():
    body = current_body()
    if body is None:
        return
    body["volume"] = float(dpg.get_value("body_volume_input"))
    refresh_selection_panel()


def translate_body(body_id, dx, dy, dz):
    body = model["bodies"].get(body_id)
    if body is None:
        return False

    for vertex in body["vertices"].values():
        vertex["x"] = float(vertex.get("x", 0.0)) + dx
        vertex["y"] = float(vertex.get("y", 0.0)) + dy
        vertex["z"] = float(vertex.get("z", 0.0)) + dz
    return True


def apply_body_translation():
    body = current_body()
    if body is None:
        return

    offset = dpg.get_value("body_translate_offset")
    dx = float(offset[0])
    dy = float(offset[1])
    dz = float(offset[2])
    translate_body(state["selected_body"], dx, dy, dz)
    refresh_all()


def duplicate_body(source_body_id=None, offset=None):
    if source_body_id is None:
        source_body_id = state["selected_body"]
    body = model["bodies"].get(source_body_id)
    if body is None:
        return None

    new_body_id = next_body_id()
    new_body = copy.deepcopy(body)
    new_body["name"] = f"{body.get('name', 'Body')}_copy"
    model["bodies"][new_body_id] = new_body

    if offset is not None:
        translate_body(new_body_id, float(offset[0]), float(offset[1]), float(offset[2]))

    state["selected_body"] = new_body_id
    state["selected_type"] = "body"
    state["selected_id"] = new_body_id
    state["selected_vertices"] = []
    refresh_all()
    return new_body_id


def duplicate_selected_body():
    offset = dpg.get_value("body_duplicate_offset") if dpg.does_item_exist("body_duplicate_offset") else [0.0, 0.0, 0.0]
    duplicate_body(offset=offset)


def delete_body(body_id=None):
    if body_id is None:
        body_id = state["selected_body"]
    if body_id not in model["bodies"]:
        return False

    del model["bodies"][body_id]

    remaining_ids = sorted(model["bodies"].keys())
    if remaining_ids:
        next_selected = remaining_ids[0]
        state["selected_body"] = next_selected
        state["selected_type"] = "body"
        state["selected_id"] = next_selected
        state["selected_vertices"] = []
    else:
        state["selected_body"] = None
        state["selected_type"] = None
        state["selected_id"] = None
        state["selected_vertices"] = []

    refresh_all()
    return True


def delete_selected_body():
    delete_body()


def refresh_selection_panel():
    if state["selected_body"] is None:
        dpg.set_value("sel_body_text", "Body: None")
        dpg.set_value("sel_type_text", "Type: None")
        dpg.set_value("sel_id_text", "ID: -")
        dpg.set_value("sel_info_text", "Info: No body")
        dpg.set_value("sel_vertices_text", "Selected Vertices: []")
        if dpg.does_item_exist("body_volume_input"):
            dpg.set_value("body_volume_input", 0.0)
        load_vertex_properties()
        refresh_view_controls()
        return

    dpg.set_value("sel_body_text", f"Body: {state['selected_body']}")

    body = current_body()
    if body is not None and dpg.does_item_exist("body_volume_input"):
        dpg.set_value("body_volume_input", float(body.get("volume", 0.0)))

    if state["selected_type"] is None:
        dpg.set_value("sel_type_text", "Type: None")
        dpg.set_value("sel_id_text", "ID: -")
        dpg.set_value("sel_info_text", "Info: No selection")
        dpg.set_value("sel_vertices_text", f"Selected Vertices: {state['selected_vertices']}")
        load_vertex_properties()
        refresh_view_controls()
        return

    dpg.set_value("sel_type_text", f"Type: {state['selected_type']}")
    dpg.set_value("sel_id_text", f"ID: {state['selected_id']}")
    dpg.set_value("sel_vertices_text", f"Selected Vertices: {state['selected_vertices']}")

    if state["selected_type"] == "body":
        dpg.set_value(
            "sel_info_text",
            f"Info: {body['name']} | V={len(body['vertices'])} E={len(body['edges'])} F={len(body['faces'])}"
        )
    elif state["selected_type"] == "vertex" and state["selected_id"] in body["vertices"]:
        v = body["vertices"][state["selected_id"]]
        dpg.set_value(
            "sel_info_text",
            f"Info: ({v['x']:.3f}, {v['y']:.3f}, {v.get('z', 0.0):.3f})"
        )
    elif state["selected_type"] == "edge" and state["selected_id"] in body["edges"]:
        a, b = body["edges"][state["selected_id"]]
        va = body["vertices"][a]
        vb = body["vertices"][b]
        length = math.sqrt(
            (va["x"] - vb["x"]) ** 2 +
            (va["y"] - vb["y"]) ** 2 +
            (va.get("z", 0.0) - vb.get("z", 0.0)) ** 2
        )
        dpg.set_value("sel_info_text", f"Info: v{a} -> v{b}, length={length:.3f}")
    elif state["selected_type"] == "face" and state["selected_id"] in body["faces"]:
        dpg.set_value("sel_info_text", f"Info: {body['faces'][state['selected_id']]}")
    else:
        dpg.set_value("sel_info_text", "Info: N/A")

    load_vertex_properties()
    refresh_view_controls()


def refresh_scene_tree():
    clear_group("tree_bodies")
    clear_group("tree_vertices")
    clear_group("tree_edges")
    clear_group("tree_faces")

    for body_id, body in model["bodies"].items():
        dpg.add_selectable(
            label=body["name"],
            parent="tree_bodies",
            callback=lambda s, a, u: set_selected_body(u),
            user_data=body_id,
            default_value=(body_id == state["selected_body"]),
        )

    body = current_body()
    if body is None:
        return

    for vid in body["vertices"]:
        dpg.add_selectable(
            label=f"Vertex {vid}",
            parent="tree_vertices",
            callback=lambda s, a, u: toggle_vertex_selection(u),
            user_data=vid,
            default_value=(vid in state["selected_vertices"]),
        )

    for eid in body["edges"]:
        dpg.add_selectable(
            label=f"Edge {eid}",
            parent="tree_edges",
            callback=lambda s, a, u: set_selection("edge", u),
            user_data=eid,
            default_value=(state["selected_type"] == "edge" and state["selected_id"] == eid),
        )

    for fid in body["faces"]:
        dpg.add_selectable(
            label=f"Face {fid}",
            parent="tree_faces",
            callback=lambda s, a, u: set_selection("face", u),
            user_data=fid,
            default_value=(state["selected_type"] == "face" and state["selected_id"] == fid),
        )


def pick_vertex(mx, my, radius=12.0):
    body = current_body()
    if body is None:
        return None

    projected = get_projected_vertices(body)
    best_vid = None
    best_d = radius * radius

    for vid, (sx, sy, _sz) in projected.items():
        dx = mx - sx
        dy = my - sy
        d = dx * dx + dy * dy
        if d <= best_d:
            best_d = d
            best_vid = vid

    return best_vid


def _item_or_descendants_hovered(tag):
    if not dpg.does_item_exist(tag):
        return False

    try:
        if dpg.is_item_hovered(tag):
            return True
    except Exception:
        pass

    try:
        children = dpg.get_item_children(tag)
    except Exception:
        return False

    for slot_children in children.values():
        for child in slot_children:
            if _item_or_descendants_hovered(child):
                return True
    return False


def mouse_over_ui():
    ui_roots = [
        "scene_tree_window",
        "workflow_window",
        "workflow_editor",
        "selection_window",
    ]
    for tag in ui_roots:
        if _item_or_descendants_hovered(tag):
            return True
    return False


def scene_interaction_allowed():
    return not mouse_over_ui()


def on_mouse_wheel(sender, app_data):
    if not scene_interaction_allowed():
        return

    wheel_delta = float(app_data)
    if wheel_delta == 0.0:
        return

    zoom_factor = 1.0 + wheel_delta * 0.1
    if zoom_factor <= 0.0:
        zoom_factor = 0.1

    mouse_x, mouse_y = dpg.get_mouse_pos(local=False)
    old_zoom = max(1.0, float(view["zoom"]))
    new_zoom = clamp(old_zoom * zoom_factor, 10.0, 2000.0)

    world_x = (mouse_x - view["pan_x"]) / old_zoom
    world_y = (view["pan_y"] - mouse_y) / old_zoom

    view["zoom"] = new_zoom
    view["pan_x"] = mouse_x - world_x * new_zoom
    view["pan_y"] = mouse_y + world_y * new_zoom

    refresh_view_controls()
    render_background()


def update_mouse_navigation():
    if not dpg.is_viewport_ok():
        return

    mouse_pos = dpg.get_mouse_pos(local=False)
    right_down = dpg.is_mouse_button_down(dpg.mvMouseButton_Right)
    middle_down = dpg.is_mouse_button_down(dpg.mvMouseButton_Middle)

    mode = None
    if scene_interaction_allowed():
        if right_down:
            mode = "rotate"
        elif middle_down:
            mode = "pan"

    if mode is None:
        interaction["mode"] = None
        interaction["last_mouse_pos"] = None
        return

    if interaction["mode"] != mode or interaction["last_mouse_pos"] is None:
        interaction["mode"] = mode
        interaction["last_mouse_pos"] = mouse_pos
        return

    last_x, last_y = interaction["last_mouse_pos"]
    dx = float(mouse_pos[0] - last_x)
    dy = float(mouse_pos[1] - last_y)
    interaction["last_mouse_pos"] = mouse_pos

    if dx == 0.0 and dy == 0.0:
        return

    if mode == "rotate":
        view["yaw"] += dx * 0.0055
        pitch_deg = math.degrees(view["pitch"]) + dy * 0.35
        view["pitch"] = math.radians(clamp(pitch_deg, -89.0, 89.0))
    elif mode == "pan":
        view["pan_x"] += dx
        view["pan_y"] += dy

    refresh_view_controls()
    render_background()


def background_click_handler():
    if mouse_over_ui():
        return

    body = current_body()
    if body is None:
        return

    mx, my = dpg.get_mouse_pos(local=False)
    vid = pick_vertex(mx, my)

    if vid is not None:
        toggle_vertex_selection(vid)


def draw_axis(w, h):
    origin_x, origin_y, _ = project_point(0.0, 0.0, 0.0)
    axis_len = 1.5

    x2, y2, _ = project_point(axis_len, 0.0, 0.0)
    yx, yy, _ = project_point(0.0, axis_len, 0.0)
    zx, zy, _ = project_point(0.0, 0.0, axis_len)

    if 0 <= origin_x <= w and 0 <= origin_y <= h:
        dpg.draw_circle((origin_x, origin_y), 4, color=(255, 255, 255, 255), fill=(255, 255, 255, 255), parent="bg_draw")
        dpg.draw_text((origin_x + 8, origin_y + 8), "O", size=14, color=(255, 255, 255, 255), parent="bg_draw")

    dpg.draw_line((origin_x, origin_y), (x2, y2), color=(255, 120, 120, 255), thickness=2, parent="bg_draw")
    dpg.draw_text((x2 + 6, y2), "X", size=14, color=(255, 120, 120, 255), parent="bg_draw")

    dpg.draw_line((origin_x, origin_y), (yx, yy), color=(120, 255, 140, 255), thickness=2, parent="bg_draw")
    dpg.draw_text((yx + 6, yy), "Y", size=14, color=(120, 255, 140, 255), parent="bg_draw")

    dpg.draw_line((origin_x, origin_y), (zx, zy), color=(120, 180, 255, 255), thickness=2, parent="bg_draw")
    dpg.draw_text((zx + 6, zy), "Z", size=14, color=(120, 180, 255, 255), parent="bg_draw")


def render_background():
    dpg.delete_item("bg_draw", children_only=True)

    w = dpg.get_viewport_client_width()
    h = dpg.get_viewport_client_height()

    dpg.draw_rectangle((0, 0), (w, h), fill=(18, 22, 30, 255), color=(18, 22, 30, 255), parent="bg_draw")

    step = 40
    for x in range(0, int(w) + step, step):
        dpg.draw_line((x, 0), (x, h), color=(55, 72, 92, 70), thickness=1, parent="bg_draw")
    for y in range(0, int(h) + step, step):
        dpg.draw_line((0, y), (w, y), color=(55, 72, 92, 70), thickness=1, parent="bg_draw")

    draw_axis(w, h)

    if not model["bodies"]:
        dpg.draw_text((720, 460), "Create a body to begin", size=22, color=(180, 190, 210, 255), parent="bg_draw")
        return

    body_draw_order = []
    projected_cache = {}
    for body_id, body in model["bodies"].items():
        projected = get_projected_vertices(body)
        projected_cache[body_id] = projected
        if projected:
            avg_depth = sum(sz for _sx, _sy, sz in projected.values()) / len(projected)
        else:
            avg_depth = 0.0
        body_draw_order.append((avg_depth, body_id, body))

    body_draw_order.sort()

    selected_body_id = state["selected_body"]

    for _body_depth, body_id, body in body_draw_order:
        projected = projected_cache[body_id]
        is_selected_body = (body_id == selected_body_id)

        for _depth, fid, vids in sort_faces_by_depth(body, projected):
            points = [(projected[vid][0], projected[vid][1]) for vid in vids if vid in projected]
            if len(points) < 3:
                continue

            fill = (55, 90, 135, 45) if not is_selected_body else (75, 120, 180, 65)
            outline = (90, 135, 195, 150) if not is_selected_body else (110, 170, 240, 190)
            thickness = 1 if not is_selected_body else 2

            if is_selected_body and state["selected_type"] == "face" and state["selected_id"] == fid:
                fill = (255, 180, 70, 90)
                outline = (255, 210, 120, 255)
                thickness = 3

            dpg.draw_polygon(points, fill=fill, color=outline, thickness=thickness, parent="bg_draw")

        edge_draw_order = []
        for eid, (a, b) in body["edges"].items():
            if a not in projected or b not in projected:
                continue
            avg_depth = (projected[a][2] + projected[b][2]) * 0.5
            edge_draw_order.append((avg_depth, eid, a, b))

        edge_draw_order.sort()
        for _depth, eid, a, b in edge_draw_order:
            va = projected[a]
            vb = projected[b]
            color = (110, 150, 190, 180) if not is_selected_body else (170, 210, 255, 230)
            thickness = 1 if not is_selected_body else 2

            if is_selected_body and state["selected_type"] == "edge" and state["selected_id"] == eid:
                color = (255, 220, 100, 255)
                thickness = 4

            dpg.draw_line((va[0], va[1]), (vb[0], vb[1]), color=color, thickness=thickness, parent="bg_draw")

        vertex_draw_order = []
        for vid, (_sx, _sy, sz) in projected.items():
            vertex_draw_order.append((sz, vid))

        vertex_draw_order.sort()
        for _depth, vid in vertex_draw_order:
            sx, sy, _sz = projected[vid]
            radius = 5 if not is_selected_body else 7
            outline = (150, 170, 195, 210) if not is_selected_body else (210, 230, 255, 255)
            fill = (60, 115, 170, 220) if not is_selected_body else (90, 170, 255, 255)

            if is_selected_body and vid in state["selected_vertices"]:
                radius = 10
                outline = (255, 230, 150, 255)
                fill = (255, 180, 70, 255)

            dpg.draw_circle((sx, sy), radius, color=outline, fill=fill, thickness=2, parent="bg_draw")
            label_color = (170, 185, 205, 220) if not is_selected_body else (235, 240, 245, 255)
            dpg.draw_text((sx + 10, sy - 8), f"b{body_id}:v{vid}", size=14, color=label_color, parent="bg_draw")


def link_callback(sender, app_data):
    dpg.add_node_link(app_data[0], app_data[1], parent=sender)


def delink_callback(sender, app_data):
    dpg.delete_item(app_data)


def rebuild_workflow():
    clear_group("workflow_editor")

    if not model["bodies"]:
        return

    x_gap = 320
    body_y_gap = 360

    for row_index, body_id in enumerate(sorted(model["bodies"].keys())):
        body = model["bodies"][body_id]
        y_base = 60 + row_index * body_y_gap
        is_selected_body = (body_id == state["selected_body"])
        body_label = f"Body: {body['name']}"
        if is_selected_body:
            body_label += " [Selected]"

        with dpg.node(label=body_label, pos=(40, y_base + 100), parent="workflow_editor"):
            with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Static):
                dpg.add_text(f"Body Root (ID={body_id})")
                dpg.add_input_text(
                    label="Name",
                    default_value=body["name"],
                    width=180,
                    callback=lambda s, a, u: rename_body_for_id(u, a),
                    user_data=body_id,
                    on_enter=True,
                )
                dpg.add_button(
                    label="Select Body",
                    width=180,
                    callback=lambda s, a, u: set_selected_body(u),
                    user_data=body_id
                )
                dpg.add_button(
                    label="Duplicate Body",
                    width=180,
                    callback=lambda s, a, u: duplicate_body(source_body_id=u, offset=(0.5, 0.5, 0.5)),
                    user_data=body_id
                )
                dpg.add_button(
                    label="Delete Body",
                    width=180,
                    callback=lambda s, a, u: delete_body(u),
                    user_data=body_id
                )
            with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Output, tag=f"body_out_{body_id}"):
                dpg.add_text("to Vertices")

        with dpg.node(label=f"Vertices (Body {body_id})", pos=(40 + x_gap, y_base), parent="workflow_editor"):
            with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Input, tag=f"vertices_in_{body_id}"):
                dpg.add_text("Body Input")
            with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Static):
                dpg.add_text(f"Count: {len(body['vertices'])}")
                for vid in body["vertices"]:
                    dpg.add_button(
                        label=f"Select v{vid}",
                        width=160,
                        callback=lambda s, a, u: select_vertex_in_body(u[0], u[1]),
                        user_data=(body_id, vid)
                    )
                dpg.add_separator()
                dpg.add_button(
                    label="Add Vertex",
                    width=160,
                    callback=lambda s, a, u: add_vertex_to_body(u),
                    user_data=body_id
                )
                dpg.add_button(
                    label="Clear Vertex Selection",
                    width=160,
                    callback=lambda s, a, u: clear_vertex_selection_for_body(u),
                    user_data=body_id
                )
            with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Output, tag=f"vertices_out_{body_id}"):
                dpg.add_text("to Edges")

        with dpg.node(label=f"Edges (Body {body_id})", pos=(40 + 2 * x_gap, y_base + 100), parent="workflow_editor"):
            with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Input, tag=f"edges_in_{body_id}"):
                dpg.add_text("Vertices Input")
            with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Static):
                dpg.add_text(f"Count: {len(body['edges'])}")
                for eid, (a, b) in body["edges"].items():
                    dpg.add_button(
                        label=f"Select e{eid}: {a}-{b}",
                        width=180,
                        callback=lambda s, a, u: select_edge_in_body(u[0], u[1]),
                        user_data=(body_id, eid)
                    )
                dpg.add_separator()
                dpg.add_button(
                    label="Add Edge From Selected Vertices",
                    width=220,
                    callback=lambda s, a, u: create_edge_for_body(u),
                    user_data=body_id
                )
            with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Output, tag=f"edges_out_{body_id}"):
                dpg.add_text("to Faces")

        with dpg.node(label=f"Faces (Body {body_id})", pos=(40 + 3 * x_gap, y_base + 200), parent="workflow_editor"):
            with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Input, tag=f"faces_in_{body_id}"):
                dpg.add_text("Edges Input")
            with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Static):
                dpg.add_text(f"Count: {len(body['faces'])}")
                for fid, vids in body["faces"].items():
                    dpg.add_button(
                        label=f"Select f{fid}: {vids}",
                        width=240,
                        callback=lambda s, a, u: select_face_in_body(u[0], u[1]),
                        user_data=(body_id, fid)
                    )
                dpg.add_separator()
                dpg.add_button(
                    label="Create Face From Selected Vertices",
                    width=240,
                    callback=lambda s, a, u: create_face_for_body(u),
                    user_data=body_id
                )

        dpg.add_node_link(f"body_out_{body_id}", f"vertices_in_{body_id}", parent="workflow_editor")
        dpg.add_node_link(f"vertices_out_{body_id}", f"edges_in_{body_id}", parent="workflow_editor")
        dpg.add_node_link(f"edges_out_{body_id}", f"faces_in_{body_id}", parent="workflow_editor")


def rename_body(new_name):
    body = current_body()
    if body is None:
        return
    if new_name.strip():
        body["name"] = new_name
    refresh_all()


def rename_body_for_id(body_id, new_name):
    body = model["bodies"].get(body_id)
    if body is None:
        return
    if new_name.strip():
        body["name"] = new_name
    refresh_all()


def add_vertex_to_body(body_id):
    if body_id not in model["bodies"]:
        return
    set_selected_body(body_id)
    add_vertex_to_current_body()


def clear_vertex_selection_for_body(body_id):
    if body_id != state["selected_body"]:
        set_selected_body(body_id)
    clear_vertex_selection()


def select_vertex_in_body(body_id, vid):
    if body_id not in model["bodies"]:
        return
    if state["selected_body"] != body_id:
        set_selected_body(body_id)
    toggle_vertex_selection(vid)


def select_edge_in_body(body_id, eid):
    if body_id not in model["bodies"]:
        return
    if state["selected_body"] != body_id:
        set_selected_body(body_id)
    set_selection("edge", eid)


def select_face_in_body(body_id, fid):
    if body_id not in model["bodies"]:
        return
    if state["selected_body"] != body_id:
        set_selected_body(body_id)
    set_selection("face", fid)


def create_edge_for_body(body_id):
    if body_id not in model["bodies"]:
        return
    if state["selected_body"] != body_id:
        set_selected_body(body_id)
    create_edge_from_selected_vertices()


def create_face_for_body(body_id):
    if body_id not in model["bodies"]:
        return
    if state["selected_body"] != body_id:
        set_selected_body(body_id)
    create_face_from_selected_vertices()


def create_body():
    body_id = next_body_id()
    model["bodies"][body_id] = {
        "name": f"Body_{body_id}",
        "volume": 0.0,
        "vertices": {},
        "edges": {},
        "faces": {},
        "face_signs": {},
        "face_signed_edges": {},
    }
    state["selected_body"] = body_id
    state["selected_type"] = "body"
    state["selected_id"] = body_id
    state["selected_vertices"] = []
    refresh_all()


def add_vertex_to_current_body():
    body = current_body()
    if body is None:
        return

    vid = next_item_id(body["vertices"])
    body["vertices"][vid] = {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0,
    }
    state["selected_type"] = "vertex"
    state["selected_id"] = vid
    state["selected_vertices"] = [vid]
    refresh_all()


def clear_vertex_selection():
    state["selected_vertices"] = []
    if state["selected_type"] == "vertex":
        state["selected_type"] = None
        state["selected_id"] = None
    refresh_all()


def edge_exists(body, a, b):
    for _, (x, y) in body["edges"].items():
        if (x == a and y == b) or (x == b and y == a):
            return True
    return False


def create_edge_from_selected_vertices():
    body = current_body()
    if body is None:
        return

    selected = state["selected_vertices"]
    if len(selected) != 2:
        return

    a, b = selected
    if a == b:
        return
    if a not in body["vertices"] or b not in body["vertices"]:
        return
    if edge_exists(body, a, b):
        return

    eid = next_item_id(body["edges"])
    body["edges"][eid] = (a, b)
    state["selected_type"] = "edge"
    state["selected_id"] = eid
    state["selected_vertices"] = []
    refresh_all()


def face_exists(body, verts):
    target = list(verts)
    for _, existing in body["faces"].items():
        if existing == target:
            return True
    return False


def has_edge_between(body, a, b):
    for _, (x, y) in body["edges"].items():
        if (x == a and y == b) or (x == b and y == a):
            return True
    return False


def create_face_from_selected_vertices():
    body = current_body()
    if body is None:
        return

    verts = state["selected_vertices"][:]
    if len(verts) < 3:
        return
    if any(v not in body["vertices"] for v in verts):
        return
    if face_exists(body, verts):
        return

    n = len(verts)
    for i in range(n):
        a = verts[i]
        b = verts[(i + 1) % n]
        if not has_edge_between(body, a, b):
            return

    fid = next_item_id(body["faces"])
    body["faces"][fid] = verts
    body.setdefault("face_signs", {})[fid] = 1
    body.setdefault("face_signed_edges", {})[fid] = face_vertices_to_signed_edges(body, verts)
    state["selected_type"] = "face"
    state["selected_id"] = fid
    state["selected_vertices"] = []
    refresh_all()


def find_signed_edge_id(edges, va, vb):
    for eid, (a, b) in edges.items():
        if a == va and b == vb:
            return eid
        if a == vb and b == va:
            return -eid
    return None


def face_vertices_to_signed_edges(body, face_vertices):
    if len(face_vertices) < 3:
        return None

    signed_edges = []
    n = len(face_vertices)

    for i in range(n):
        va = face_vertices[i]
        vb = face_vertices[(i + 1) % n]
        signed_eid = find_signed_edge_id(body["edges"], va, vb)
        if signed_eid is None:
            return None
        signed_edges.append(signed_eid)

    return signed_edges


def get_face_signed_edges(body, fid):
    stored = body.get("face_signed_edges", {}).get(fid)
    if stored:
        return list(stored)
    face_vertices = body.get("faces", {}).get(fid)
    if not face_vertices:
        return None
    return face_vertices_to_signed_edges(body, face_vertices)


def parse_ints(tokens, context):
    values = []
    for token in tokens:
        try:
            values.append(int(token))
        except ValueError as exc:
            raise ValueError(f"{context} contains a non-integer token: {token}") from exc
    return values


def parse_model_text(text):
    if not text or not text.strip():
        raise ValueError("Import text is empty")

    sections = {
        "vertices": {},
        "edges": {},
        "faces": {},
        "bodies": []
    }

    current_section = None
    saw_dimension = False

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("//"):
            continue

        lower = line.lower()
        if lower == "read":
            break
        if lower.startswith("surface_dimension"):
            parts = line.split()
            if len(parts) != 2:
                raise ValueError(f"Line {line_no}: SURFACE_DIMENSION format is invalid")
            if parts[1] != "2":
                raise ValueError(f"Line {line_no}: only SURFACE_DIMENSION 2 is supported")
            continue
        if lower.startswith("space_dimension"):
            parts = line.split()
            if len(parts) != 2:
                raise ValueError(f"Line {line_no}: SPACE_DIMENSION format is invalid")
            if parts[1] != "3":
                raise ValueError(f"Line {line_no}: only SPACE_DIMENSION 3 is supported")
            saw_dimension = True
            continue

        if lower in {"vertices", "edges", "faces", "bodies"}:
            current_section = lower
            continue

        if current_section is None:
            raise ValueError(f"Line {line_no}: content appears before any section header")

        parts = line.split()

        if current_section == "vertices":
            if len(parts) != 4:
                raise ValueError(f"Line {line_no}: vertex line must be 'id x y z'")
            vid = int(parts[0])
            if vid in sections["vertices"]:
                raise ValueError(f"Line {line_no}: duplicate vertex id {vid}")
            sections["vertices"][vid] = {
                "x": float(parts[1]),
                "y": float(parts[2]),
                "z": float(parts[3]),
            }

        elif current_section == "edges":
            if len(parts) != 3:
                raise ValueError(f"Line {line_no}: edge line must be 'id v1 v2'")
            eid = int(parts[0])
            if eid in sections["edges"]:
                raise ValueError(f"Line {line_no}: duplicate edge id {eid}")
            a = int(parts[1])
            b = int(parts[2])
            sections["edges"][eid] = (a, b)

        elif current_section == "faces":
            if len(parts) < 4:
                raise ValueError(f"Line {line_no}: face line must include at least 3 signed edges")
            fid = int(parts[0])
            if fid in sections["faces"]:
                raise ValueError(f"Line {line_no}: duplicate face id {fid}")
            sections["faces"][fid] = parse_ints(parts[1:], f"Line {line_no}: face {fid}")

        elif current_section == "bodies":
            bid = int(parts[0])
            volume = 0.0
            face_tokens = parts[1:]
            if "volume" in face_tokens:
                volume_idx = face_tokens.index("volume")
                if volume_idx + 1 >= len(face_tokens):
                    raise ValueError(f"Line {line_no}: missing volume value")
                volume = float(face_tokens[volume_idx + 1])
                face_tokens = face_tokens[:volume_idx]
            body_faces = parse_ints(face_tokens, f"Line {line_no}: body {bid}") if face_tokens else []
            sections["bodies"].append({
                "id": bid,
                "face_ids": body_faces,
                "volume": volume,
            })

    if not saw_dimension:
        raise ValueError("Missing SPACE_DIMENSION 3 header")

    for eid, (a, b) in sections["edges"].items():
        if a not in sections["vertices"] or b not in sections["vertices"]:
            raise ValueError(f"Edge {eid} references a missing vertex")

    for fid, signed_edges in sections["faces"].items():
        for signed_eid in signed_edges:
            if abs(signed_eid) not in sections["edges"]:
                raise ValueError(f"Face {fid} references a missing edge {signed_eid}")

    for body in sections["bodies"]:
        for fid in body["face_ids"]:
            if abs(fid) not in sections["faces"]:
                raise ValueError(f"Body {body['id']} references a missing face {fid}")

    return sections


def signed_edge_to_oriented_vertices(edges, signed_eid):
    eid = abs(signed_eid)
    a, b = edges[eid]
    if signed_eid < 0:
        return b, a
    return a, b


def signed_edges_to_vertex_loop(edges, signed_edges):
    if len(signed_edges) < 3:
        raise ValueError("A face must contain at least 3 signed edges")

    oriented = [signed_edge_to_oriented_vertices(edges, signed_eid) for signed_eid in signed_edges]

    for i in range(len(oriented)):
        curr_start, curr_end = oriented[i]
        next_start, _next_end = oriented[(i + 1) % len(oriented)]
        if curr_end != next_start:
            raise ValueError(
                f"Face edge chain is not closed: edge {signed_edges[i]} does not connect to {signed_edges[(i + 1) % len(oriented)]}"
            )

    vertices = [start for start, _end in oriented]
    if len(set(vertices)) != len(vertices):
        raise ValueError("Face contains duplicate vertices in its loop")

    return vertices


def polygon_normal(vertices_xyz):
    if len(vertices_xyz) < 3:
        return (0.0, 0.0, 0.0)

    nx = 0.0
    ny = 0.0
    nz = 0.0
    count = len(vertices_xyz)

    for i in range(count):
        x1, y1, z1 = vertices_xyz[i]
        x2, y2, z2 = vertices_xyz[(i + 1) % count]
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)

    return (nx, ny, nz)


def dot3(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def average_point(points):
    if not points:
        return (0.0, 0.0, 0.0)
    count = float(len(points))
    return (
        sum(p[0] for p in points) / count,
        sum(p[1] for p in points) / count,
        sum(p[2] for p in points) / count,
    )


def get_face_vertices_xyz(body, face_vertices):
    points = []
    for vid in face_vertices:
        v = body["vertices"][vid]
        points.append((float(v.get("x", 0.0)), float(v.get("y", 0.0)), float(v.get("z", 0.0))))
    return points


def compute_face_body_sign(body, face_vertices, stored_sign=None):
    face_points = get_face_vertices_xyz(body, face_vertices)
    if len(face_points) < 3:
        return stored_sign if stored_sign in (-1, 1) else 1

    normal = polygon_normal(face_points)
    body_center = average_point([
        (float(v.get("x", 0.0)), float(v.get("y", 0.0)), float(v.get("z", 0.0)))
        for v in body["vertices"].values()
    ])
    face_center = average_point(face_points)
    outward_hint = (
        face_center[0] - body_center[0],
        face_center[1] - body_center[1],
        face_center[2] - body_center[2],
    )
    orientation_score = dot3(normal, outward_hint)

    if abs(orientation_score) <= 1e-9:
        return stored_sign if stored_sign in (-1, 1) else 1
    return 1 if orientation_score > 0.0 else -1


def build_body_from_import(parsed, body_record, display_name):
    global_vertices = parsed["vertices"]
    global_edges = parsed["edges"]
    global_faces = parsed["faces"]

    used_face_ids = body_record["face_ids"]
    used_edge_ids = set()
    used_vertex_ids = set()

    local_faces = {}
    ordered_global_face_ids = []
    local_face_signs = {}
    local_face_signed_edges = {}

    for new_fid, signed_global_fid in enumerate(used_face_ids):
        global_fid = abs(signed_global_fid)
        signed_edges = global_faces[global_fid]
        face_vertices = signed_edges_to_vertex_loop(global_edges, signed_edges)
        local_faces[new_fid] = face_vertices
        ordered_global_face_ids.append(global_fid)
        local_face_signs[new_fid] = 1 if signed_global_fid > 0 else -1

        for signed_eid in signed_edges:
            eid = abs(signed_eid)
            used_edge_ids.add(eid)
            a, b = global_edges[eid]
            used_vertex_ids.add(a)
            used_vertex_ids.add(b)

    vertex_id_map = {global_vid: new_vid for new_vid, global_vid in enumerate(sorted(used_vertex_ids))}
    edge_id_map = {global_eid: new_eid for new_eid, global_eid in enumerate(sorted(used_edge_ids))}

    body_vertices = {}
    for global_vid, local_vid in vertex_id_map.items():
        gv = global_vertices[global_vid]
        body_vertices[local_vid] = {
            "x": float(gv["x"]),
            "y": float(gv["y"]),
            "z": float(gv["z"]),
        }

    body_edges = {}
    for global_eid, local_eid in edge_id_map.items():
        a, b = global_edges[global_eid]
        body_edges[local_eid] = (vertex_id_map[a], vertex_id_map[b])

    remapped_faces = {}
    for local_fid, signed_global_fid in enumerate(used_face_ids):
        global_fid = abs(signed_global_fid)
        face_vertices = signed_edges_to_vertex_loop(global_edges, global_faces[global_fid])
        remapped_faces[local_fid] = [vertex_id_map[vid] for vid in face_vertices]
        remapped_signed_edges = []
        for signed_global_eid in global_faces[global_fid]:
            sign = 1 if signed_global_eid > 0 else -1
            remapped_signed_edges.append(sign * edge_id_map[abs(signed_global_eid)])
        local_face_signed_edges[local_fid] = remapped_signed_edges

    return {
        "name": display_name,
        "volume": float(body_record.get("volume", 0.0)),
        "vertices": body_vertices,
        "edges": body_edges,
        "faces": remapped_faces,
        "face_signs": local_face_signs,
        "face_signed_edges": local_face_signed_edges,
    }


def import_model_text(text, replace_existing=True):
    parsed = parse_model_text(text)

    imported_bodies = {}
    base_body_id = 0 if replace_existing else next_body_id()

    for offset, body_record in enumerate(parsed["bodies"]):
        body_id = base_body_id + offset
        imported_bodies[body_id] = build_body_from_import(parsed, body_record, f"ImportedBody_{body_record['id']}")

    if replace_existing:
        model["bodies"] = imported_bodies
    else:
        model["bodies"].update(imported_bodies)

    if imported_bodies:
        first_body_id = sorted(imported_bodies.keys())[0]
        state["selected_body"] = first_body_id
        state["selected_type"] = "body"
        state["selected_id"] = first_body_id
        state["selected_vertices"] = []
    else:
        state["selected_body"] = None
        state["selected_type"] = None
        state["selected_id"] = None
        state["selected_vertices"] = []

    refresh_all()
    return len(imported_bodies)


def import_from_preview():
    try:
        text = dpg.get_value("import_preview")
        count = import_model_text(text, replace_existing=bool(dpg.get_value("import_replace_existing")))
        dpg.set_value("import_status", f"Imported {count} body(s) from preview")
    except Exception as e:
        dpg.set_value("import_status", f"Import failed: {e}")


def load_import_file_to_preview():
    file_path = dpg.get_value("import_file_path").strip()
    if not file_path:
        dpg.set_value("import_status", "Please enter an import file path")
        return
    if not os.path.exists(file_path):
        dpg.set_value("import_status", f"File not found: {file_path}")
        return

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            dpg.set_value("import_preview", f.read())
        dpg.set_value("import_status", f"Loaded file into preview: {file_path}")
    except Exception as e:
        dpg.set_value("import_status", f"Load failed: {e}")


def import_from_file():
    file_path = dpg.get_value("import_file_path").strip()
    if not file_path:
        dpg.set_value("import_status", "Please enter an import file path")
        return
    if not os.path.exists(file_path):
        dpg.set_value("import_status", f"File not found: {file_path}")
        return

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            text = f.read()
        count = import_model_text(text, replace_existing=bool(dpg.get_value("import_replace_existing")))
        dpg.set_value("import_preview", text)
        dpg.set_value("import_status", f"Imported {count} body(s) from file")
    except Exception as e:
        dpg.set_value("import_status", f"Import failed: {e}")



def norm3(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def summarize_validation_report(report):
    if not report["body_reports"]:
        return "No bodies to validate"

    error_count = sum(len(body_report["errors"]) for body_report in report["body_reports"])
    warning_count = sum(len(body_report["warnings"]) for body_report in report["body_reports"])
    if error_count == 0 and warning_count == 0:
        return f"Validation passed for {len(report['body_reports'])} body(s)"
    return f"Validation found {error_count} error(s) and {warning_count} warning(s) across {len(report['body_reports'])} body(s)"


def validate_body_for_sefit(body_id, body):
    errors = []
    warnings = []
    info = []

    vertices = body.get("vertices", {})
    edges = body.get("edges", {})
    faces = body.get("faces", {})
    face_signs = body.get("face_signs", {})

    info.append(f"vertices={len(vertices)} edges={len(edges)} faces={len(faces)}")

    if len(vertices) < 4:
        warnings.append("Body has fewer than 4 vertices; unlikely to form a closed 3D body")
    if len(edges) < 6:
        warnings.append("Body has fewer than 6 edges; unlikely to form a closed 3D body")
    if len(faces) < 4:
        warnings.append("Body has fewer than 4 faces; unlikely to form a closed 3D body")

    undirected_edge_usage = {}
    directed_edge_balance = {}
    face_centers = []
    nonzero_normals = 0

    for fid in sorted(faces.keys()):
        face_vertices = faces[fid]
        if len(face_vertices) < 3:
            errors.append(f"Face {fid} has fewer than 3 vertices")
            continue
        if len(set(face_vertices)) != len(face_vertices):
            errors.append(f"Face {fid} contains duplicate vertices")

        for vid in face_vertices:
            if vid not in vertices:
                errors.append(f"Face {fid} references missing vertex {vid}")

        signed_edges = get_face_signed_edges(body, fid)
        if signed_edges is None:
            errors.append(f"Face {fid} is not bounded by a valid closed edge loop")
            continue

        face_points = get_face_vertices_xyz(body, face_vertices)
        normal = polygon_normal(face_points)
        normal_length = norm3(normal)
        if normal_length <= 1e-9:
            warnings.append(f"Face {fid} has near-zero normal; points may be collinear or degenerate")
        else:
            nonzero_normals += 1

        face_centers.append(average_point(face_points))

        for signed_eid in signed_edges:
            eid = abs(signed_eid)
            if eid not in edges:
                errors.append(f"Face {fid} references missing edge {signed_eid}")
                continue

            a, b = signed_edge_to_oriented_vertices(edges, signed_eid)
            key = tuple(sorted((a, b)))
            undirected_edge_usage[key] = undirected_edge_usage.get(key, 0) + 1
            directed_edge_balance[(a, b)] = directed_edge_balance.get((a, b), 0) + 1
            directed_edge_balance[(b, a)] = directed_edge_balance.get((b, a), 0) - 1

        computed_sign = compute_face_body_sign(body, face_vertices, face_signs.get(fid))
        stored_sign = face_signs.get(fid)
        if stored_sign not in (-1, 1):
            warnings.append(f"Face {fid} has no stored body sign; using computed sign {computed_sign}")
        elif stored_sign != computed_sign:
            warnings.append(f"Face {fid} stored sign {stored_sign} differs from computed sign {computed_sign}")

    referenced_edge_ids = set()
    for fid, face_vertices in faces.items():
        signed_edges = get_face_signed_edges(body, fid)
        if signed_edges:
            referenced_edge_ids.update(abs(signed_eid) for signed_eid in signed_edges)

    for eid, (a, b) in sorted(edges.items()):
        if a not in vertices or b not in vertices:
            errors.append(f"Edge {eid} references missing vertex {a if a not in vertices else b}")
        if a == b:
            errors.append(f"Edge {eid} is degenerate because both endpoints are vertex {a}")
        if eid not in referenced_edge_ids:
            warnings.append(f"Edge {eid} is not used by any face")

    for key, count in sorted(undirected_edge_usage.items()):
        if count < 2:
            errors.append(f"Edge {key[0]}-{key[1]} is used by only {count} face(s); body is open along this edge")
        elif count > 2:
            errors.append(f"Edge {key[0]}-{key[1]} is used by {count} faces; non-manifold topology")

    for (a, b), balance in sorted(directed_edge_balance.items()):
        if balance != 0:
            warnings.append(f"Directed edge orientation imbalance on {a}->{b}; adjacent face winding may be inconsistent")

    if face_centers:
        body_center = average_point(face_centers)
        info.append(f"approx_center=({body_center[0]:.4f}, {body_center[1]:.4f}, {body_center[2]:.4f})")
    info.append(f"nonzero_face_normals={nonzero_normals}/{len(faces)}")

    return {
        "body_id": body_id,
        "body_name": body.get("name", f"Body_{body_id}"),
        "errors": errors,
        "warnings": warnings,
        "info": info,
    }


def validate_model_for_sefit():
    body_reports = []
    for body_id in sorted(model["bodies"].keys()):
        body_reports.append(validate_body_for_sefit(body_id, model["bodies"][body_id]))
    return {
        "body_reports": body_reports,
    }


def format_validation_report(report):
    lines = []
    lines.append("SE-FIT / Surface Evolver Validation Report")
    lines.append("=" * 42)
    lines.append(summarize_validation_report(report))
    lines.append("")

    if not report["body_reports"]:
        lines.append("No bodies available.")
        return "\n".join(lines)

    for body_report in report["body_reports"]:
        lines.append(f"Body {body_report['body_id']}: {body_report['body_name']}")
        for item in body_report["info"]:
            lines.append(f"  [info] {item}")
        if body_report["errors"]:
            for item in body_report["errors"]:
                lines.append(f"  [error] {item}")
        else:
            lines.append("  [error] none")
        if body_report["warnings"]:
            for item in body_report["warnings"]:
                lines.append(f"  [warn] {item}")
        else:
            lines.append("  [warn] none")
        lines.append("")

    return "\n".join(lines).rstrip()


def validate_and_show_report():
    report = validate_model_for_sefit()
    summary = summarize_validation_report(report)
    if dpg.does_item_exist("validation_status"):
        dpg.set_value("validation_status", summary)
    if dpg.does_item_exist("validation_report"):
        dpg.set_value("validation_report", format_validation_report(report))
    if dpg.does_item_exist("export_status"):
        dpg.set_value("export_status", summary)


def export_to_preview_with_validation():
    report = validate_model_for_sefit()
    dpg.set_value("export_preview", export_model_text())
    summary = summarize_validation_report(report)
    if dpg.does_item_exist("validation_status"):
        dpg.set_value("validation_status", summary)
    if dpg.does_item_exist("validation_report"):
        dpg.set_value("validation_report", format_validation_report(report))
    dpg.set_value("export_status", f"Preview updated | {summary}")

def export_model_text():
    lines = []
    lines.append("SPACE_DIMENSION 3")
    lines.append("SURFACE_DIMENSION 2")
    lines.append("")

    global_vertices = []
    global_edges = []
    global_faces = []
    global_bodies = []

    vertex_offset = 0
    edge_offset = 0
    face_offset = 0

    for body_id in sorted(model["bodies"].keys()):
        body = model["bodies"][body_id]

        local_vertex_ids = sorted(body["vertices"].keys())
        local_edge_ids = sorted(body["edges"].keys())
        local_face_ids = sorted(body["faces"].keys())

        vertex_id_map = {}
        edge_id_map = {}
        face_id_map = {}

        for old_vid in local_vertex_ids:
            new_vid = vertex_offset + len(vertex_id_map) + 1
            vertex_id_map[old_vid] = new_vid

            v = body["vertices"][old_vid]
            x = float(v.get("x", 0.0))
            y = float(v.get("y", 0.0))
            z = float(v.get("z", 0.0))

            global_vertices.append((new_vid, x, y, z))

        vertex_offset += len(local_vertex_ids)

        for old_eid in local_edge_ids:
            new_eid = edge_offset + len(edge_id_map) + 1
            edge_id_map[old_eid] = new_eid

            a, b = body["edges"][old_eid]
            global_edges.append((new_eid, vertex_id_map[a], vertex_id_map[b]))

        edge_offset += len(local_edge_ids)

        body_face_refs = []

        for old_fid in local_face_ids:
            face_vertices = body["faces"][old_fid]
            signed_local_edges = get_face_signed_edges(body, old_fid)

            if signed_local_edges is None:
                continue

            try:
                signed_edges_to_vertex_loop(body["edges"], signed_local_edges)
            except Exception:
                repaired = face_vertices_to_signed_edges(body, face_vertices)
                if repaired is not None:
                    signed_local_edges = repaired
                    body.setdefault("face_signed_edges", {})[old_fid] = repaired
                else:
                    continue

            signed_global_edges = []
            for signed_eid in signed_local_edges:
                sign = 1 if signed_eid > 0 else -1
                abs_eid = abs(signed_eid)
                new_abs_eid = edge_id_map[abs_eid]
                signed_global_edges.append(sign * new_abs_eid)

            new_fid = face_offset + len(face_id_map) + 1
            face_id_map[old_fid] = new_fid
            face_sign = body.get("face_signs", {}).get(old_fid)
            if face_sign not in (-1, 1):
                face_sign = compute_face_body_sign(body, face_vertices, face_sign)
            body_face_refs.append(face_sign * new_fid)

            global_faces.append((new_fid, signed_global_edges))

        face_offset += len(face_id_map)

        volume = float(body.get("volume", 0.0))
        global_bodies.append((len(global_bodies) + 1, body_face_refs, volume))

    lines.append("vertices")
    for vid, x, y, z in global_vertices:
        lines.append(f"{vid} {x} {y} {z}")

    lines.append("edges")
    for eid, a, b in global_edges:
        lines.append(f"{eid} {a} {b}")

    lines.append("faces")
    for fid, signed_edges in global_faces:
        edge_text = " ".join(str(e) for e in signed_edges)
        lines.append(f"{fid} {edge_text}")

    lines.append("bodies")
    for bid, face_refs, volume in global_bodies:
        if face_refs:
            face_text = " ".join(str(fid) for fid in face_refs)
            lines.append(f"{bid} {face_text} volume {volume}")
        else:
            lines.append(f"{bid} volume {volume}")

    lines.append("")
    lines.append("read")
    return "\n".join(lines)


def export_to_preview():
    dpg.set_value("export_preview", export_model_text())
    dpg.set_value("export_status", "Preview updated")


def save_export_to_file():
    text = export_model_text()
    file_path = dpg.get_value("export_file_path").strip()

    if not file_path:
        dpg.set_value("export_status", "Please enter a file path")
        return

    try:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(text)
        dpg.set_value("export_status", f"Exported: {file_path}")
    except Exception as e:
        dpg.set_value("export_status", f"Export failed: {e}")


dpg.create_context()

with dpg.theme(tag="panel_theme"):
    with dpg.theme_component(dpg.mvAll):
        dpg.add_theme_style(dpg.mvStyleVar_WindowRounding, 8)
        dpg.add_theme_style(dpg.mvStyleVar_FrameRounding, 5)
        dpg.add_theme_style(dpg.mvStyleVar_WindowPadding, 10, 10)
        dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 6, 5)
        dpg.add_theme_style(dpg.mvStyleVar_ItemSpacing, 8, 8)
        dpg.add_theme_color(dpg.mvThemeCol_WindowBg, (28, 34, 44, 240))
        dpg.add_theme_color(dpg.mvThemeCol_TitleBg, (45, 58, 78, 220))
        dpg.add_theme_color(dpg.mvThemeCol_TitleBgActive, (60, 90, 120, 240))
        dpg.add_theme_color(dpg.mvThemeCol_FrameBg, (42, 50, 65, 220))
        dpg.add_theme_color(dpg.mvThemeCol_Button, (60, 90, 120, 190))
        dpg.add_theme_color(dpg.mvThemeCol_ButtonHovered, (80, 120, 160, 230))
        dpg.add_theme_color(dpg.mvThemeCol_ButtonActive, (95, 140, 185, 255))

with dpg.viewport_drawlist(front=False, tag="bg_draw"):
    pass

with dpg.window(label="Scene Tree", pos=(20, 20), width=260, height=920, tag="scene_tree_window"):
    dpg.add_button(label="Create Body", width=-1, callback=create_body)
    dpg.add_separator()
    with dpg.tree_node(label="Bodies", default_open=True):
        dpg.add_group(tag="tree_bodies")
    with dpg.tree_node(label="Vertices", default_open=True):
        dpg.add_group(tag="tree_vertices")
    with dpg.tree_node(label="Edges", default_open=True):
        dpg.add_group(tag="tree_edges")
    with dpg.tree_node(label="Faces", default_open=True):
        dpg.add_group(tag="tree_faces")

with dpg.window(label="Workflow", pos=(300, 20), width=960, height=920, tag="workflow_window"):
    with dpg.node_editor(
        tag="workflow_editor",
        callback=link_callback,
        delink_callback=delink_callback,
        minimap=True,
        minimap_location=dpg.mvNodeMiniMap_Location_BottomRight
    ):
        pass

with dpg.window(label="Selection / Properties", pos=(1280, 20), width=390, height=920, tag="selection_window"):
    dpg.add_text("Selection")
    dpg.add_separator()
    dpg.add_text("Body: None", tag="sel_body_text")
    dpg.add_text("Type: None", tag="sel_type_text")
    dpg.add_text("ID: -", tag="sel_id_text")
    dpg.add_text("Info: No body", tag="sel_info_text")
    dpg.add_text("Selected Vertices: []", tag="sel_vertices_text")

    dpg.add_separator()
    dpg.add_text("Vertex Properties")
    dpg.add_text("Select exactly one vertex to edit", tag="vertex_prop_hint")
    dpg.add_input_int(label="Vertex ID", tag="vertex_prop_id", default_value=-1, readonly=True)
    dpg.add_input_floatx(label="Position", tag="vertex_prop_pos", size=3, default_value=(0.0, 0.0, 0.0))
    dpg.add_button(label="Apply Vertex Position", width=-1, callback=apply_vertex_position)

    dpg.add_separator()
    dpg.add_text("View Controls")
    dpg.add_input_float(label="Yaw (deg)", tag="view_yaw_deg", default_value=18.0, step=1.0)
    dpg.add_input_float(label="Pitch (deg)", tag="view_pitch_deg", default_value=-56.0, step=1.0)
    dpg.add_input_float(label="Zoom", tag="view_zoom", default_value=130.0, step=1.0)
    dpg.add_checkbox(label="Perspective", tag="view_perspective", default_value=True)
    dpg.add_input_float(label="Perspective Distance", tag="view_perspective_distance", default_value=10.0, step=0.5)
    dpg.add_input_floatx(label="Pan", tag="view_pan", size=2, default_value=(760.0, 330.0))
    dpg.add_button(label="Apply View", width=-1, callback=apply_view_settings)
    dpg.add_button(label="Reset View", width=-1, callback=reset_view)
    dpg.add_text("Right:Rotate Middle:Pan Scroll:Zoom")

    dpg.add_separator()
    dpg.add_text("Body Properties")
    dpg.add_input_float(label="Volume", tag="body_volume_input", default_value=0.0, step=0.1)
    dpg.add_button(label="Apply Body Volume", width=-1, callback=apply_body_volume)
    dpg.add_input_floatx(label="Translate (dx,dy,dz)", tag="body_translate_offset", size=3, default_value=(0.0, 0.0, 0.0))
    dpg.add_button(label="Translate Selected Body", width=-1, callback=apply_body_translation)
    dpg.add_input_floatx(label="Duplicate Offset", tag="body_duplicate_offset", size=3, default_value=(0.5, 0.5, 0.5))
    dpg.add_button(label="Duplicate Selected Body", width=-1, callback=duplicate_selected_body)
    dpg.add_button(label="Delete Selected Body", width=-1, callback=delete_selected_body)

    dpg.add_separator()
    dpg.add_text("Import")
    dpg.add_input_text(label="Import File Path", tag="import_file_path", default_value="import.txt")
    dpg.add_checkbox(label="Replace Existing Bodies", tag="import_replace_existing", default_value=True)
    dpg.add_button(label="Load File To Preview", width=-1, callback=load_import_file_to_preview)
    dpg.add_button(label="Import From File", width=-1, callback=import_from_file)
    dpg.add_button(label="Import From Preview", width=-1, callback=import_from_preview)
    dpg.add_text("", tag="import_status")
    dpg.add_input_text(
        label="Import Preview",
        tag="import_preview",
        multiline=True,
        width=-1,
        height=220
    )

    dpg.add_separator()
    dpg.add_text("Export")
    dpg.add_input_text(label="File Path", tag="export_file_path", default_value="export.txt")
    dpg.add_button(label="Export To Preview", width=-1, callback=export_to_preview_with_validation)
    dpg.add_button(label="Validate SE-FIT Model", width=-1, callback=validate_and_show_report)
    dpg.add_button(label="Save Export File", width=-1, callback=save_export_to_file)
    dpg.add_text("", tag="export_status")
    dpg.add_text("", tag="validation_status")
    dpg.add_input_text(
        label="Preview",
        tag="export_preview",
        multiline=True,
        width=-1,
        height=160,
        readonly=True
    )
    dpg.add_input_text(
        label="Validation Report",
        tag="validation_report",
        multiline=True,
        width=-1,
        height=180,
        readonly=True
    )

    dpg.add_separator()
    dpg.add_button(label="Clear Selection", width=-1, callback=clear_selection)

for tag in ["scene_tree_window", "workflow_window", "selection_window"]:
    dpg.bind_item_theme(tag, "panel_theme")

with dpg.handler_registry():
    dpg.add_mouse_click_handler(button=dpg.mvMouseButton_Left, callback=lambda: background_click_handler())
    dpg.add_mouse_wheel_handler(callback=on_mouse_wheel)

dpg.create_viewport(
    title="Body Workflow + Vertex Editing + Perspective + Export",
    width=APP_W,
    height=APP_H,
    resizable=True
)

dpg.setup_dearpygui()
dpg.show_viewport()

refresh_view_controls()
refresh_all()

while dpg.is_dearpygui_running():
    update_mouse_navigation()
    dpg.render_dearpygui_frame()

dpg.destroy_context()
