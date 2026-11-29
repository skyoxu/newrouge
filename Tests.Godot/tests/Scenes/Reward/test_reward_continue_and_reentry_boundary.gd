extends "res://addons/gdUnit4/src/GdUnitTestSuite.gd"

const MAIN_SCENE := preload("res://Game.Godot/Scenes/Main.tscn")
const REWARD_PACKED := preload("res://Game.Godot/Scenes/Reward.tscn")
const EVENT_BUS_SCRIPT := preload("res://Game.Godot/Adapters/EventBusAdapter.cs")
const THIN_ADAPTER_SCRIPT := preload("res://Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs")

const AUTOSAVE_PATH := "user://autosave_slot.json"
const MAP_SCENE := "res://Game.Godot/Scenes/Map/Map.tscn"
const COMBAT_SCENE := "res://Game.Godot/Scenes/Combat.tscn"
const REWARD_SCENE := "res://Game.Godot/Scenes/Reward.tscn"
const SETTLEMENT_SCENE := "res://Game.Godot/Scenes/Settlement.tscn"

const BLOCKED_DIALOG_PATH := "ContinueBlockedDialog"
const BLOCKED_MESSAGE_PATH := "ContinueBlockedDialog/MarginContainer/VBox/MessageLabel"
const BLOCKED_NEW_RUN_PATH := "ContinueBlockedDialog/MarginContainer/VBox/ButtonRow/BtnNewRun"
const BLOCKED_RETURN_PATH := "ContinueBlockedDialog/MarginContainer/VBox/ButtonRow/BtnReturnToMenu"

var _bus: Node
var _events: Array[String] = []
var _previous_locale: String = "en"


func before_test() -> void:
	_previous_locale = TranslationServer.get_locale()
	TranslationServer.set_locale("en")
	_remove_autosave_files()
	_events.clear()
	_bus = EVENT_BUS_SCRIPT.new()
	_bus.name = "EventBus"
	get_tree().root.add_child(_bus)
	_bus.connect("DomainEventEmitted", Callable(self, "_on_event"))


func after_test() -> void:
	if is_instance_valid(_bus):
		if _bus.get_parent() != null:
			_bus.get_parent().remove_child(_bus)
		_bus.free()
	_bus = null
	_remove_autosave_files()
	await get_tree().process_frame
	TranslationServer.set_locale(_previous_locale)


func _on_event(type, _source, _data_json, _id, _spec, _ct, _ts) -> void:
	_events.append(str(type))


func _remove_autosave_files() -> void:
	var abs_path := ProjectSettings.globalize_path(AUTOSAVE_PATH)
	if FileAccess.file_exists(abs_path):
		DirAccess.remove_absolute(abs_path)
	var tmp_path := abs_path + ".tmp"
	if FileAccess.file_exists(tmp_path):
		DirAccess.remove_absolute(tmp_path)


func _read_autosave_bytes() -> PackedByteArray:
	var abs_path := ProjectSettings.globalize_path(AUTOSAVE_PATH)
	if not FileAccess.file_exists(abs_path):
		return PackedByteArray()
	return FileAccess.get_file_as_bytes(abs_path)


func _read_autosave_text() -> String:
	var file := FileAccess.open(AUTOSAVE_PATH, FileAccess.READ)
	if file == null:
		return ""
	var content := file.get_as_text()
	file.close()
	return content


func _write_autosave_text(payload: String) -> void:
	var file := FileAccess.open(AUTOSAVE_PATH, FileAccess.WRITE)
	assert_object(file).is_not_null()
	file.store_string(payload)
	file.flush()
	file.close()


func _spawn_main_on_map() -> Control:
	var main: Control = auto_free(MAIN_SCENE.instantiate() as Control)
	add_child(main)
	await get_tree().process_frame
	var nav := main.get_node("ScreenNavigator")
	nav.UseFadeTransition = false
	nav.call("SwitchTo", MAP_SCENE)
	await get_tree().process_frame
	main.call("ResetMapRouteProgressForTest")
	return main


func _spawn_main_on_menu() -> Control:
	var main: Control = auto_free(MAIN_SCENE.instantiate() as Control)
	add_child(main)
	await get_tree().process_frame
	var nav := main.get_node("ScreenNavigator")
	nav.UseFadeTransition = false
	if nav.has_method("ClearRouteHistoryForTest"):
		nav.call("ClearRouteHistoryForTest")
	return main


func _scene_path(main: Control) -> String:
	var nav := main.get_node("ScreenNavigator")
	return str(nav.call("GetCurrentScenePathForTest"))


func _current_reward_scene(main: Control) -> Control:
	var root := main.get_node("ScreenRoot")
	if root.get_child_count() == 0:
		return null
	return root.get_child(root.get_child_count() - 1) as Control


func _enter_reward(main: Control, node_id: String, node_type: String) -> Control:
	var entered := main.call("StartMapNodeRouteForTest", node_id, node_type, true, "") as Dictionary
	assert_bool(bool(entered.get("ok", false))).is_true()
	var completed := main.call("CompleteMapNodeFlowForTest") as Dictionary
	assert_bool(bool(completed.get("ok", false))).is_true()
	await get_tree().process_frame
	assert_str(_scene_path(main)).is_equal(REWARD_SCENE)
	var reward := _current_reward_scene(main)
	assert_object(reward).is_not_null()
	return reward


func _find_reward_row_button(reward: Control, title_fragment: String) -> Button:
	var list := reward.get_node_or_null("RootMargin/VBox/RewardListScroll/RewardList")
	if list == null:
		return null
	var needle := title_fragment.strip_edges().to_lower()
	for row in list.get_children():
		if row is HBoxContainer and row.get_child_count() >= 2:
			var btn := row.get_child(1)
			if btn is Button:
				var text := str((btn as Button).text).strip_edges().to_lower()
				if needle.is_empty() or text.find(needle) >= 0:
					return btn as Button
	return null


func _build_non_reward_autosave(save_point_id: String, route_owner: String) -> String:
	var state_payload := {
		"route_owner": route_owner,
		"difficulty": {
			"difficulty_id": 1,
			"label_key": "difficulty.label.default",
			"description_key": "difficulty.description.default",
			"ruleset_id": "ruleset.default"
		}
	}
	var state_json := JSON.stringify(state_payload)
	var envelope := {
		"run_id": "run-56-combat-boundary",
		"save_point_id": save_point_id,
		"schema_version": "1.0.0",
		"saved_at": "2026-11-30T08:00:00Z",
		"state_json": state_json,
		"integrity_hash": state_json.sha256_text()
	}
	return JSON.stringify(envelope)


func test_same_session_reentry_and_adapter_recreation_preserve_locked_offers_and_zero_rng_drift() -> void:
	var main := await _spawn_main_on_map()
	var reward := await _enter_reward(main, "combat-01", "combat")
	var bridge = main.call("GetRewardSessionBridge")
	var context_id := str(main.call("GetActiveRewardContextId"))
	var initial_adapter: Node = reward.call("GetThinAdapter")

	var initial_ids := (reward.call("GetOfferedCardIdsForTest") as Array).duplicate()
	var initial_snap := initial_adapter.call("GetImmutableSnapshotForView") as Dictionary
	var initial_display_order := (initial_snap.get("display_order", []) as Array).duplicate()
	var initial_stable_ids := (initial_snap.get("stable_ids", []) as Array).duplicate()
	var initial_stream_pos := int(initial_snap.get("stream_position", -1))

	assert_int(initial_ids.size()).is_equal(3)
	assert_int(int(initial_snap.get("autosave_write_count", 0))).is_equal(1)
	assert_int(int(bridge.get("DiskAutosaveWriteCount"))).is_equal(1)

	# Pure UI interactions: candidate highlight, overlay preview/back, locale toggle -> 0 RNG drift, 0 disk writes.
	(reward.get_node("VBox/CardList/CardSlot1/Body/ArtButton") as TextureButton).emit_signal("pressed")
	(reward.get_node("VBox/CardList/CardSlot3/Body/ArtButton") as TextureButton).emit_signal("pressed")
	var card_row := _find_reward_row_button(reward, "card")
	assert_object(card_row).is_not_null()
	card_row.emit_signal("pressed")
	(reward.get_node("CardChoiceOverlay/Shell/ChoiceVBox/ChoiceActions/BackButton") as Button).emit_signal("pressed")
	reward.call("SetLocaleForTest", "zh-CN")
	reward.call("SetLocaleForTest", "en")

	var after_ui_snap := initial_adapter.call("GetImmutableSnapshotForView") as Dictionary
	assert_int(int(after_ui_snap.get("stream_position", -2))).is_equal(initial_stream_pos)
	assert_array(after_ui_snap.get("display_order", []) as Array).is_equal(initial_display_order)
	assert_array(after_ui_snap.get("stable_ids", []) as Array).is_equal(initial_stable_ids)
	assert_int(int(bridge.get("DiskAutosaveWriteCount"))).is_equal(1)

	# Destroy and recreate RewardSceneThinAdapter on the same RewardScene.
	reward.remove_child(initial_adapter)
	initial_adapter.free()
	var recreated_adapter: Node = auto_free(THIN_ADAPTER_SCRIPT.new())
	reward.add_child(recreated_adapter)
	var rebound := bool(recreated_adapter.call("BindScene", reward, bridge, main, context_id))
	assert_bool(rebound).is_true()
	assert_bool(bool(recreated_adapter.get("IsBindingValid"))).is_true()
	assert_bool(bool(recreated_adapter.get("IsLocked"))).is_false()

	var recreated_snap := recreated_adapter.call("GetImmutableSnapshotForView") as Dictionary
	assert_array(recreated_adapter.call("GetOfferedCardIdsForView") as Array).is_equal(initial_ids)
	assert_array(recreated_snap.get("display_order", []) as Array).is_equal(initial_display_order)
	assert_array(recreated_snap.get("stable_ids", []) as Array).is_equal(initial_stable_ids)
	assert_int(int(recreated_snap.get("stream_position", -2))).is_equal(initial_stream_pos)
	assert_int(int(bridge.get("DiskAutosaveWriteCount"))).is_equal(1)

	# Full scene exit and re-entry rebinds a new RewardScene + adapter to identical locked offers with 0 extra disk writes.
	var nav := main.get_node("ScreenNavigator")
	nav.call("SwitchTo", MAP_SCENE)
	await get_tree().process_frame
	nav.call("SwitchTo", REWARD_SCENE)
	await get_tree().process_frame

	var reentered_reward := _current_reward_scene(main)
	var reentered_adapter: Node = reentered_reward.call("GetThinAdapter")
	var reentered_snap := reentered_adapter.call("GetImmutableSnapshotForView") as Dictionary
	assert_array(reentered_reward.call("GetOfferedCardIdsForTest") as Array).is_equal(initial_ids)
	assert_array(reentered_snap.get("display_order", []) as Array).is_equal(initial_display_order)
	assert_array(reentered_snap.get("stable_ids", []) as Array).is_equal(initial_stable_ids)
	assert_int(int(reentered_snap.get("stream_position", -2))).is_equal(initial_stream_pos)
	assert_int(int(bridge.get("DiskAutosaveWriteCount"))).is_equal(1)


func test_post_settlement_adapter_recreation_stays_locked_with_zero_new_permissions() -> void:
	var main := await _spawn_main_on_map()
	var reward := await _enter_reward(main, "combat-01", "combat")
	var bridge = main.call("GetRewardSessionBridge")
	var context_id := str(main.call("GetActiveRewardContextId"))
	var deck_before := (main.call("GetRunDeckCardIdsForTest") as Array).duplicate()

	(reward.get_node("VBox/CardList/CardSlot1/Body/ArtButton") as TextureButton).emit_signal("pressed")
	(reward.get_node("VBox/Actions/ConfirmButton") as Button).emit_signal("pressed")
	var gold_row := _find_reward_row_button(reward, "gold")
	assert_object(gold_row).is_not_null()
	gold_row.emit_signal("pressed")

	assert_str(_scene_path(main)).is_equal(MAP_SCENE)
	var settled_deck_count := (main.call("GetRunDeckCardIdsForTest") as Array).size()
	assert_int(settled_deck_count).is_equal(deck_before.size() + 1)
	assert_int(int(bridge.get("DiskAutosaveWriteCount"))).is_equal(2)

	# Recreate a brand-new Reward.tscn + RewardSceneThinAdapter bound to the already-settled context.
	var fresh_reward: Control = auto_free(REWARD_PACKED.instantiate() as Control)
	var fresh_adapter: Node = auto_free(THIN_ADAPTER_SCRIPT.new())
	var bound := bool(fresh_adapter.call("BindScene", fresh_reward, bridge, main, context_id))
	assert_bool(bound).is_true()
	assert_bool(bool(fresh_adapter.get("IsLocked"))).is_true()
	assert_str(str(fresh_adapter.get("FeedbackText"))).is_equal("Reward is locked.")
	assert_bool((fresh_reward.get_node("VBox/Actions/ConfirmButton") as Button).disabled).is_true()
	assert_bool((fresh_reward.get_node("VBox/Actions/SkipButton") as Button).disabled).is_true()
	assert_bool((fresh_reward.get_node("RootMargin/VBox/RewardActions/SkipAllButton") as Button).disabled).is_true()

	var dup_select := fresh_adapter.call("OnSelectCandidate", 0) as Dictionary
	var dup_confirm := fresh_adapter.call("OnConfirmPressed") as Dictionary
	var dup_skip := fresh_adapter.call("OnSkipPressed") as Dictionary
	var dup_skip_all := fresh_adapter.call("OnSkipAllPressed") as Dictionary
	assert_bool(bool(dup_select.get("ok", true))).is_false()
	assert_bool(bool(dup_confirm.get("ok", true))).is_false()
	assert_bool(bool(dup_skip.get("ok", true))).is_false()
	assert_bool(bool(dup_skip_all.get("ok", true))).is_false()
	assert_int((main.call("GetRunDeckCardIdsForTest") as Array).size()).is_equal(settled_deck_count)
	assert_int(int(bridge.get("DiskAutosaveWriteCount"))).is_equal(2)


func test_cross_restart_continue_from_reward_lock_restores_exact_offers_and_settles_to_map() -> void:
	var run1 := await _spawn_main_on_map()
	var reward1 := await _enter_reward(run1, "combat-01", "combat")
	var adapter1: Node = reward1.call("GetThinAdapter")
	var context_id := str(run1.call("GetActiveRewardContextId"))
	var snap1 := adapter1.call("GetImmutableSnapshotForView") as Dictionary
	var offered_ids_1 := (reward1.call("GetOfferedCardIdsForTest") as Array).duplicate()
	var display_order_1 := (snap1.get("display_order", []) as Array).duplicate()
	var stable_ids_1 := (snap1.get("stable_ids", []) as Array).duplicate()
	var stream_pos_1 := int(snap1.get("stream_position", -1))
	var deck_before := (run1.call("GetRunDeckCardIdsForTest") as Array).duplicate()
	var gold_before := int((run1.call("GetRunStateForTest") as Dictionary).get("gold", 0))

	assert_bool(FileAccess.file_exists(AUTOSAVE_PATH)).is_true()
	var saved_env := JSON.parse_string(_read_autosave_text()) as Dictionary
	assert_str(str(saved_env.get("save_point_id", ""))).is_equal("reward_lock:" + context_id)
	assert_str(str(saved_env.get("reward_schema_version", ""))).is_equal("newrouge.reward-state.v1")

	# Tear down Run 1 to simulate full process restart.
	run1.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame

	# Run 2 starts fresh on MainMenu and clicks real BtnContinue.
	_events.clear()
	var run2 := await _spawn_main_on_menu()
	var menu2 := run2.get_node("MenuLayer/MainMenu") as Control
	var continue_btn := menu2.get_node("VBox/BtnContinue") as Button
	assert_bool(continue_btn.disabled).is_false()
	continue_btn.emit_signal("pressed")
	await get_tree().process_frame
	await get_tree().process_frame

	assert_bool(_events.has("core.run.resumed")).is_true()
	assert_bool(menu2.visible).is_false()
	assert_str(_scene_path(run2)).is_equal(REWARD_SCENE)

	var reward2 := _current_reward_scene(run2)
	assert_object(reward2).is_not_null()
	var adapter2: Node = reward2.call("GetThinAdapter")
	assert_bool(bool(adapter2.get("IsBindingValid"))).is_true()
	assert_bool(bool(adapter2.get("IsLocked"))).is_false()

	var snap2 := adapter2.call("GetImmutableSnapshotForView") as Dictionary
	assert_array(reward2.call("GetOfferedCardIdsForTest") as Array).is_equal(offered_ids_1)
	assert_array(snap2.get("display_order", []) as Array).is_equal(display_order_1)
	assert_array(snap2.get("stable_ids", []) as Array).is_equal(stable_ids_1)
	assert_int(int(snap2.get("stream_position", -2))).is_equal(stream_pos_1)

	# Claim card #2 and gold via real UI controls on Run 2.
	(reward2.get_node("VBox/CardList/CardSlot2/Body/ArtButton") as TextureButton).emit_signal("pressed")
	(reward2.get_node("VBox/Actions/ConfirmButton") as Button).emit_signal("pressed")
	var gold_row2 := _find_reward_row_button(reward2, "gold")
	assert_object(gold_row2).is_not_null()
	gold_row2.emit_signal("pressed")
	await get_tree().process_frame

	assert_str(_scene_path(run2)).is_equal(MAP_SCENE)
	var deck_after := (run2.call("GetRunDeckCardIdsForTest") as Array).duplicate()
	assert_int(deck_after.size()).is_equal(deck_before.size() + 1)
	assert_str(str(deck_after.back())).is_equal(str(offered_ids_1[1]))
	assert_int(int((run2.call("GetRunStateForTest") as Dictionary).get("gold", 0))).is_greater(gold_before)
	assert_int(int(run2.call("GetMapRouteCompletedNodeCountForTest"))).is_equal(1)

	var settled_env := JSON.parse_string(_read_autosave_text()) as Dictionary
	assert_str(str(settled_env.get("save_point_id", ""))).is_equal("reward_settled:" + context_id)


func test_cross_restart_continue_from_reward_settled_routes_to_map_with_zero_duplicate_grant() -> void:
	var run1 := await _spawn_main_on_map()
	var reward1 := await _enter_reward(run1, "combat-01", "combat")
	var context_id := str(run1.call("GetActiveRewardContextId"))
	var deck_before := (run1.call("GetRunDeckCardIdsForTest") as Array).duplicate()
	var gold_before := int((run1.call("GetRunStateForTest") as Dictionary).get("gold", 0))

	(reward1.get_node("VBox/CardList/CardSlot3/Body/ArtButton") as TextureButton).emit_signal("pressed")
	(reward1.get_node("VBox/Actions/ConfirmButton") as Button).emit_signal("pressed")
	# Partial-entry boundary guard: gold is still unresolved, so Boundary 2 cannot be written yet.
	var bridge1 = run1.call("GetRewardSessionBridge")
	assert_bool(bool(bridge1.call("WriteBoundaryAutosaveToSlot", context_id))).is_false()
	assert_str(str(bridge1.get("LastAutosaveWriteError"))).is_equal("partial_entries_unresolved")
	assert_int(int(bridge1.get("DiskAutosaveWriteCount"))).is_equal(1)

	var gold_row := _find_reward_row_button(reward1, "gold")
	assert_object(gold_row).is_not_null()
	gold_row.emit_signal("pressed")
	await get_tree().process_frame

	var settled_deck := (run1.call("GetRunDeckCardIdsForTest") as Array).duplicate()
	var settled_gold := int((run1.call("GetRunStateForTest") as Dictionary).get("gold", 0))
	assert_int(settled_deck.size()).is_equal(deck_before.size() + 1)
	assert_int(settled_gold).is_greater(gold_before)

	run1.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame

	_events.clear()
	var run2 := await _spawn_main_on_menu()
	var menu2 := run2.get_node("MenuLayer/MainMenu") as Control
	var continue_btn := menu2.get_node("VBox/BtnContinue") as Button
	assert_bool(continue_btn.disabled).is_false()
	continue_btn.emit_signal("pressed")
	await get_tree().process_frame
	await get_tree().process_frame

	assert_bool(_events.has("core.run.resumed")).is_true()
	assert_bool(menu2.visible).is_false()
	assert_str(_scene_path(run2)).is_equal(MAP_SCENE)
	assert_array(run2.call("GetRunDeckCardIdsForTest") as Array).is_equal(settled_deck)
	assert_int(int((run2.call("GetRunStateForTest") as Dictionary).get("gold", 0))).is_equal(settled_gold)
	assert_int(int(run2.call("GetMapRouteCompletedNodeCountForTest"))).is_equal(1)

	# Recreating RewardSceneThinAdapter on a restored reward_settled:<ctx> must not double-commit route return.
	var bridge2 = run2.call("GetRewardSessionBridge")
	var fresh_reward: Control = auto_free(REWARD_PACKED.instantiate() as Control)
	var fresh_adapter: Node = auto_free(THIN_ADAPTER_SCRIPT.new())
	assert_bool(bool(fresh_adapter.call("BindScene", fresh_reward, bridge2, run2, context_id))).is_true()
	var dup_route := fresh_adapter.call("OnRouteReturnRequested") as Dictionary
	assert_bool(bool(dup_route.get("route_transition_committed", true))).is_false()
	assert_bool(bool(dup_route.get("transition_committed", true))).is_false()
	assert_int(int(run2.call("GetMapRouteCompletedNodeCountForTest"))).is_equal(1)


func test_cross_restart_continue_from_boss_reward_settled_routes_to_settlement_with_zero_duplicate_grant() -> void:
	var run1 := await _spawn_main_on_map()
	var reward1 := await _enter_reward(run1, "boss-01", "boss")
	var deck_before := (run1.call("GetRunDeckCardIdsForTest") as Array).duplicate()

	(reward1.get_node("RootMargin/VBox/RewardActions/SkipAllButton") as Button).emit_signal("pressed")
	await get_tree().process_frame
	assert_str(_scene_path(run1)).is_equal(SETTLEMENT_SCENE)

	var settled_env := JSON.parse_string(_read_autosave_text()) as Dictionary
	assert_bool(str(settled_env.get("save_point_id", "")).begins_with("reward_settled:")).is_true()

	run1.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame

	_events.clear()
	var run2 := await _spawn_main_on_menu()
	var menu2 := run2.get_node("MenuLayer/MainMenu") as Control
	(menu2.get_node("VBox/BtnContinue") as Button).emit_signal("pressed")
	await get_tree().process_frame
	await get_tree().process_frame

	assert_bool(_events.has("core.run.resumed")).is_true()
	assert_str(_scene_path(run2)).is_equal(SETTLEMENT_SCENE)
	assert_array(run2.call("GetRunDeckCardIdsForTest") as Array).is_equal(deck_before)
	assert_int(int(run2.call("GetMapRouteCompletedNodeCountForTest"))).is_equal(1)


func test_combat_entry_resumes_combat_and_atomic_write_failure_preserves_previous_valid_autosave() -> void:
	# Part A: Combat entry save resumes Combat initial state (ADR-0032).
	_write_autosave_text(_build_non_reward_autosave("combat_entry", "combat"))
	var combat_run := await _spawn_main_on_menu()
	var combat_menu := combat_run.get_node("MenuLayer/MainMenu") as Control
	(combat_menu.get_node("VBox/BtnContinue") as Button).emit_signal("pressed")
	await get_tree().process_frame
	await get_tree().process_frame
	assert_str(_scene_path(combat_run)).is_equal(COMBAT_SCENE)
	combat_run.queue_free()
	await get_tree().process_frame

	# Part B: Simulated atomic write failure on Boundary 2 preserves Boundary 1 byte-for-byte.
	var run_fail2 := await _spawn_main_on_map()
	var reward := await _enter_reward(run_fail2, "combat-01", "combat")
	var bridge = run_fail2.call("GetRewardSessionBridge")
	var lock_bytes_before := _read_autosave_bytes()
	assert_int(lock_bytes_before.size()).is_greater(0)

	bridge.call("SetSimulateAtomicWriteFailureForTest", true)
	(reward.get_node("RootMargin/VBox/RewardActions/SkipAllButton") as Button).emit_signal("pressed")
	await get_tree().process_frame

	assert_str(str(bridge.get("LastAutosaveWriteError"))).is_equal("simulated_atomic_write_failure")
	assert_bool(FileAccess.file_exists(ProjectSettings.globalize_path(AUTOSAVE_PATH) + ".tmp")).is_false()
	assert_that(_read_autosave_bytes()).is_equal(lock_bytes_before)

	# Part C: Simulated atomic write failure on Boundary 1 preserves prior valid Map autosave byte-for-byte.
	run_fail2.queue_free()
	await get_tree().process_frame

	var run_fail1 := await _spawn_main_on_map()
	_write_autosave_text(_build_non_reward_autosave("map", "map"))
	var map_bytes_before := _read_autosave_bytes()
	var bridge1 = run_fail1.call("GetRewardSessionBridge")
	bridge1.call("SetSimulateAtomicWriteFailureForTest", true)
	await _enter_reward(run_fail1, "combat-01", "combat")

	assert_str(str(bridge1.get("LastAutosaveWriteError"))).is_equal("simulated_atomic_write_failure")
	assert_bool(FileAccess.file_exists(ProjectSettings.globalize_path(AUTOSAVE_PATH) + ".tmp")).is_false()
	assert_that(_read_autosave_bytes()).is_equal(map_bytes_before)


func test_continue_blocks_corrupt_version_incompatible_and_tampered_reward_saves_without_modifying_disk() -> void:
	# Produce a genuine reward_lock envelope as the mutation base.
	var seed_run := await _spawn_main_on_map()
	await _enter_reward(seed_run, "combat-01", "combat")
	var valid_raw := _read_autosave_text()
	assert_str(valid_raw).is_not_empty()
	seed_run.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame

	# Case 1: Corrupt truncated JSON.
	var corrupt_raw := "{\"run_id\":\"run-corrupt\",\"save_point_id\":\"reward_lock:broken"

	# Case 2: Incompatible reward_schema_version.
	var ver_env := (JSON.parse_string(valid_raw) as Dictionary).duplicate(true)
	ver_env["reward_schema_version"] = "newrouge.reward-state.v999"
	var version_raw := JSON.stringify(ver_env)

	# Case 3: Tampered candidate cardId inside state_json with recomputed outer integrity_hash.
	var tamper_env := (JSON.parse_string(valid_raw) as Dictionary).duplicate(true)
	var state_dict := JSON.parse_string(str(tamper_env["state_json"])) as Dictionary
	var candidates := state_dict["candidates"] as Array
	(candidates[0] as Dictionary)["cardId"] = "card.warrior.tampered_illegal"
	var tampered_state_json := JSON.stringify(state_dict)
	tamper_env["state_json"] = tampered_state_json
	tamper_env["integrity_hash"] = tampered_state_json.sha256_text()
	var tampered_raw := JSON.stringify(tamper_env)

	# Case 4: Stripped session_context_json and session_integrity_hash.
	var stripped_env := (JSON.parse_string(valid_raw) as Dictionary).duplicate(true)
	stripped_env.erase("session_context_json")
	stripped_env.erase("session_integrity_hash")
	var stripped_raw := JSON.stringify(stripped_env)

	# Case 5: Tampered session_context_json card id with recomputed session_integrity_hash.
	var ctx_card_env := (JSON.parse_string(valid_raw) as Dictionary).duplicate(true)
	var ctx_card_dict := JSON.parse_string(str(ctx_card_env["session_context_json"])) as Dictionary
	var ctx_entries := ctx_card_dict["entries"] as Array
	var mutated_card := false
	for entry_item in ctx_entries:
		var entry_dict := entry_item as Dictionary
		if str(entry_dict.get("rewardType", "")).ends_with("_card_choice"):
			var entry_cards := entry_dict["cards"] as Array
			if entry_cards.size() > 0:
				(entry_cards[0] as Dictionary)["id"] = "card.warrior.forged_session_card"
				mutated_card = true
				break
	assert_bool(mutated_card).is_true()
	var ctx_card_json := JSON.stringify(ctx_card_dict)
	ctx_card_env["session_context_json"] = ctx_card_json
	ctx_card_env["session_integrity_hash"] = ctx_card_json.sha256_text()
	var ctx_card_raw := JSON.stringify(ctx_card_env)

	# Case 6: Tampered session_context_json resolutionState with recomputed session_integrity_hash.
	var ctx_state_env := (JSON.parse_string(valid_raw) as Dictionary).duplicate(true)
	var ctx_state_dict := JSON.parse_string(str(ctx_state_env["session_context_json"])) as Dictionary
	var ctx_state_entries := ctx_state_dict["entries"] as Array
	assert_int(ctx_state_entries.size()).is_greater(0)
	(ctx_state_entries[0] as Dictionary)["resolutionState"] = "Claimed"
	var ctx_state_json := JSON.stringify(ctx_state_dict)
	ctx_state_env["session_context_json"] = ctx_state_json
	ctx_state_env["session_integrity_hash"] = ctx_state_json.sha256_text()
	var ctx_state_raw := JSON.stringify(ctx_state_env)

	var cases := [
		{"label": "corrupt", "payload": corrupt_raw, "expected_fragment": "integrity"},
		{"label": "version_incompatible", "payload": version_raw, "expected_fragment": "migration"},
		{"label": "tampered_candidate", "payload": tampered_raw, "expected_fragment": "validation"},
		{"label": "stripped_session_context", "payload": stripped_raw, "expected_fragment": "integrity"},
		{"label": "tampered_session_card_id", "payload": ctx_card_raw, "expected_fragment": "validation"},
		{"label": "tampered_session_resolution_state", "payload": ctx_state_raw, "expected_fragment": "validation"}
	]

	for case_item in cases:
		_events.clear()
		_remove_autosave_files()
		_write_autosave_text(str(case_item["payload"]))
		var bytes_before := _read_autosave_bytes()

		var main := await _spawn_main_on_menu()
		var menu := main.get_node("MenuLayer/MainMenu") as Control
		var continue_btn := menu.get_node("VBox/BtnContinue") as Button
		assert_bool(continue_btn.disabled).is_true()
		assert_bool(bool(menu.call("InvokePrimaryActionForTest", "continue"))).is_true()
		await get_tree().process_frame
		await get_tree().process_frame

		var dialog := menu.get_node(BLOCKED_DIALOG_PATH) as Control
		var msg_label := menu.get_node(BLOCKED_MESSAGE_PATH) as Label
		var new_run_btn := menu.get_node(BLOCKED_NEW_RUN_PATH) as Button
		var return_btn := menu.get_node(BLOCKED_RETURN_PATH) as Button

		assert_bool(_events.has("core.run.continue.blocked")).is_true()
		assert_bool(_events.has("core.run.resumed")).is_false()
		assert_bool(menu.visible).is_true()
		assert_bool(dialog.visible).is_true()
		assert_bool(new_run_btn.visible).is_true()
		assert_bool(return_btn.visible).is_true()
		assert_bool(msg_label.text.to_lower().find(str(case_item["expected_fragment"])) >= 0).is_true()
		assert_str(_scene_path(main)).is_empty()
		assert_that(_read_autosave_bytes()).is_equal(bytes_before)

		main.queue_free()
		await get_tree().process_frame
