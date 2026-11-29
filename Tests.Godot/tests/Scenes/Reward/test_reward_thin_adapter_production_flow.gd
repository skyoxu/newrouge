extends "res://addons/gdUnit4/src/GdUnitTestSuite.gd"

const MAIN_SCENE := preload("res://Game.Godot/Scenes/Main.tscn")
const REWARD_PACKED := preload("res://Game.Godot/Scenes/Reward.tscn")
const EVENT_BUS_SCRIPT := preload("res://Game.Godot/Adapters/EventBusAdapter.cs")
const THIN_ADAPTER_SCRIPT := preload("res://Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs")
const SESSION_BRIDGE_SCRIPT := preload("res://Game.Godot/Scripts/Reward/RewardProductionSessionBridge.cs")

const MAP_SCENE := "res://Game.Godot/Scenes/Map/Map.tscn"
const REWARD_SCENE := "res://Game.Godot/Scenes/Reward.tscn"
const SETTLEMENT_SCENE := "res://Game.Godot/Scenes/Settlement.tscn"

var _main: Control
var _bus: Node
var _previous_locale: String = "en"


func before_test() -> void:
	_previous_locale = TranslationServer.get_locale()
	TranslationServer.set_locale("en")
	_bus = auto_free(EVENT_BUS_SCRIPT.new())
	_bus.name = "EventBus"
	get_tree().root.add_child(_bus)
	_main = auto_free(MAIN_SCENE.instantiate() as Control)
	add_child(_main)
	await get_tree().process_frame
	var nav := _main.get_node("ScreenNavigator")
	nav.UseFadeTransition = false
	nav.call("SwitchTo", MAP_SCENE)
	await get_tree().process_frame
	_main.call("ResetMapRouteProgressForTest")


func after_test() -> void:
	await get_tree().process_frame
	TranslationServer.set_locale(_previous_locale)


func _scene_path() -> String:
	return str(_main.get_node("ScreenNavigator").call("GetCurrentScenePathForTest"))


func _reward_scene() -> Control:
	var root := _main.get_node("ScreenRoot")
	return root.get_child(root.get_child_count() - 1) as Control


func _deck_ids() -> Array:
	return (_main.call("GetRunDeckCardIdsForTest") as Array).duplicate()


func _run_gold() -> int:
	var state := _main.call("GetRunStateForTest") as Dictionary
	return int(state.get("gold", 0))


func _enter_reward(node_id: String, node_type: String) -> Control:
	var entered := _main.call("StartMapNodeRouteForTest", node_id, node_type, true, "") as Dictionary
	assert_bool(bool(entered.get("ok", false))).is_true()
	var completed := _main.call("CompleteMapNodeFlowForTest") as Dictionary
	assert_bool(bool(completed.get("ok", false))).is_true()
	await get_tree().process_frame
	assert_str(_scene_path()).is_equal(REWARD_SCENE)
	var reward := _reward_scene()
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


func test_native_reward_scene_attaches_valid_thin_adapter_and_preserves_manual_surface() -> void:
	var reward := await _enter_reward("combat-01", "combat")
	var adapter: Node = reward.call("GetThinAdapter")
	assert_object(adapter).is_not_null()
	assert_bool(bool(adapter.get("IsBindingValid"))).is_true()
	assert_str(str(adapter.get("BindingErrorCode"))).is_empty()

	for slot_index in range(1, 4):
		var slot := reward.get_node("VBox/CardList/CardSlot%d" % slot_index) as PanelContainer
		var art_button := reward.get_node("VBox/CardList/CardSlot%d/Body/ArtButton" % slot_index) as TextureButton
		assert_object(slot).is_not_null()
		assert_bool(slot.visible).is_true()
		assert_object(art_button).is_not_null()
		assert_object(art_button.texture_normal).is_not_null()

	var legacy_vbox := reward.get_node("VBox") as Control
	assert_float(legacy_vbox.offset_left).is_equal(12.0)
	assert_float(legacy_vbox.offset_top).is_equal(12.0)
	assert_float(legacy_vbox.offset_right).is_equal(732.0)
	assert_float(legacy_vbox.offset_bottom).is_equal(1032.0)

	var root_margin := reward.get_node("RootMargin") as MarginContainer
	assert_int(root_margin.get_theme_constant("margin_left")).is_equal(48)
	assert_int(root_margin.get_theme_constant("margin_top")).is_equal(36)
	assert_int(root_margin.get_theme_constant("margin_right")).is_equal(48)
	assert_int(root_margin.get_theme_constant("margin_bottom")).is_equal(36)

	var overlay_shell := reward.get_node("CardChoiceOverlay/Shell") as Control
	assert_float(overlay_shell.offset_left).is_equal(72.0)
	assert_float(overlay_shell.offset_top).is_equal(48.0)
	assert_float(overlay_shell.offset_right).is_equal(-72.0)
	assert_float(overlay_shell.offset_bottom).is_equal(-48.0)

	var title_label := reward.get_node("RootMargin/VBox/Title") as Label
	var confirm_button := reward.get_node("VBox/Actions/ConfirmButton") as Button
	reward.call("SetLocaleForTest", "en")
	var en_title := title_label.text
	var en_confirm := confirm_button.text
	assert_str(en_title).is_not_empty()
	assert_str(en_confirm).is_not_empty()

	reward.call("SetLocaleForTest", "zh-CN")
	var zh_title := title_label.text
	var zh_confirm := confirm_button.text
	assert_str(zh_title).is_not_empty()
	assert_str(zh_confirm).is_not_empty()
	assert_str(zh_title).is_not_equal(en_title)
	assert_str(zh_confirm).is_not_equal(en_confirm)

	reward.call("SetLocaleForTest", "en")
	assert_str(title_label.text).is_equal(en_title)
	assert_str(confirm_button.text).is_equal(en_confirm)

	var snapshot_before := adapter.call("GetImmutableSnapshotForView") as Dictionary
	var original_context_id := str(snapshot_before.get("context_id", ""))
	var original_offers := snapshot_before.get("offers", []) as Array
	var original_first_card_id := str((original_offers[0] as Dictionary).get("id", ""))
	var original_entry_count := (snapshot_before.get("entries", []) as Array).size()

	snapshot_before["context_id"] = "tampered-context"
	snapshot_before["source"] = "tampered-source"
	(original_offers[0] as Dictionary)["id"] = "tampered-card-id"
	(snapshot_before["entries"] as Array).clear()

	var snapshot_after := adapter.call("GetImmutableSnapshotForView") as Dictionary
	assert_str(str(snapshot_after.get("context_id", ""))).is_equal(original_context_id)
	assert_str(str(snapshot_after.get("source", ""))).is_equal("shared-card-pool")
	var offers_after := snapshot_after.get("offers", []) as Array
	assert_int(offers_after.size()).is_equal(3)
	assert_str(str((offers_after[0] as Dictionary).get("id", ""))).is_equal(original_first_card_id)
	assert_int((snapshot_after.get("entries", []) as Array).size()).is_equal(original_entry_count)


func test_unselected_confirm_and_overlay_back_button_preserve_locked_offers_and_rng() -> void:
	var reward := await _enter_reward("combat-01", "combat")
	var adapter: Node = reward.call("GetThinAdapter")
	var deck_before := _deck_ids()
	var initial_snapshot := adapter.call("GetImmutableSnapshotForView") as Dictionary
	var initial_display_order := (initial_snapshot.get("display_order", []) as Array).duplicate()
	var initial_stable_ids := (initial_snapshot.get("stable_ids", []) as Array).duplicate()
	var initial_stream_pos := int(initial_snapshot.get("stream_position", -1))

	var confirm_button := reward.get_node("VBox/Actions/ConfirmButton") as Button
	assert_bool(confirm_button.disabled).is_false()
	confirm_button.emit_signal("pressed")

	var confirm_result := adapter.call("OnConfirmPressed") as Dictionary
	assert_bool(bool(confirm_result.get("ok", true))).is_false()
	assert_bool(bool(confirm_result.get("writeback_committed", true))).is_false()
	assert_bool(bool(confirm_result.get("route_transition_committed", true))).is_false()
	assert_str(str(adapter.get("FeedbackText"))).is_equal("Select a reward first.")
	assert_str(_scene_path()).is_equal(REWARD_SCENE)
	assert_array(_deck_ids()).is_equal(deck_before)

	var blocked_return := adapter.call("OnRouteReturnRequested") as Dictionary
	assert_bool(bool(blocked_return.get("ok", true))).is_false()
	assert_bool(bool(blocked_return.get("transition_committed", true))).is_false()
	assert_int(int(blocked_return.get("total_transitions", -1))).is_equal(0)
	assert_str(str(adapter.get("FeedbackText"))).is_equal("Select a reward first.")
	assert_str(_scene_path()).is_equal(REWARD_SCENE)

	var card_row_button := _find_reward_row_button(reward, "card")
	assert_object(card_row_button).is_not_null()
	card_row_button.emit_signal("pressed")
	var overlay := reward.get_node("CardChoiceOverlay") as Control
	assert_bool(overlay.visible).is_true()

	var back_button := reward.get_node("CardChoiceOverlay/Shell/ChoiceVBox/ChoiceActions/BackButton") as Button
	assert_object(back_button).is_not_null()
	back_button.emit_signal("pressed")
	assert_bool(overlay.visible).is_false()
	assert_str(_scene_path()).is_equal(REWARD_SCENE)
	assert_array(_deck_ids()).is_equal(deck_before)

	var after_snapshot := adapter.call("GetImmutableSnapshotForView") as Dictionary
	assert_array(after_snapshot.get("display_order", []) as Array).is_equal(initial_display_order)
	assert_array(after_snapshot.get("stable_ids", []) as Array).is_equal(initial_stable_ids)
	assert_int(int(after_snapshot.get("stream_position", -2))).is_equal(initial_stream_pos)
	assert_int(int(after_snapshot.get("committed_writeback_count", -1))).is_equal(0)
	assert_int(int(after_snapshot.get("route_transition_count", -1))).is_equal(0)


func test_real_controls_confirm_and_duplicate_submissions_commit_once_and_return_to_map() -> void:
	var reward := await _enter_reward("combat-01", "combat")
	var adapter: Node = reward.call("GetThinAdapter")
	var context_id := str(_main.call("GetActiveRewardContextId"))
	var bridge = _main.call("GetRewardSessionBridge")
	var deck_before := _deck_ids()
	var gold_before := _run_gold()
	var offered_ids := reward.call("GetOfferedCardIdsForTest") as Array
	assert_int(offered_ids.size()).is_equal(3)

	var entries := reward.call("GetVisibleRewardEntriesForTest") as Array
	var expected_gold := 0
	for entry in entries:
		if str((entry as Dictionary).get("reward_type", "")) == "gold":
			expected_gold = int(((entry as Dictionary).get("config", {}) as Dictionary).get("amount", 0))
	assert_int(expected_gold).is_greater(0)

	var slot2_button := reward.get_node("VBox/CardList/CardSlot2/Body/ArtButton") as TextureButton
	slot2_button.emit_signal("pressed")
	assert_int(int(adapter.get("SelectedCandidateIndex"))).is_equal(1)

	var confirm_button := reward.get_node("VBox/Actions/ConfirmButton") as Button
	confirm_button.emit_signal("pressed")
	assert_int(_deck_ids().size()).is_equal(deck_before.size() + 1)
	assert_str(str(_deck_ids().back())).is_equal(str(offered_ids[1]))
	assert_str(_scene_path()).is_equal(REWARD_SCENE)

	var gold_row_button := _find_reward_row_button(reward, "gold")
	assert_object(gold_row_button).is_not_null()
	gold_row_button.emit_signal("pressed")

	assert_str(_scene_path()).is_equal(MAP_SCENE)
	assert_int(int(_main.call("GetMapRouteCompletedNodeCountForTest"))).is_equal(1)
	assert_int(_deck_ids().size()).is_equal(deck_before.size() + 1)
	assert_int(_run_gold()).is_equal(gold_before + expected_gold)

	var dup_confirm := adapter.call("OnConfirmPressed") as Dictionary
	var dup_skip := adapter.call("OnSkipPressed") as Dictionary
	var dup_skip_all := adapter.call("OnSkipAllPressed") as Dictionary
	var dup_return := adapter.call("OnRouteReturnRequested") as Dictionary
	assert_bool(bool(dup_confirm.get("ok", true))).is_false()
	assert_bool(bool(dup_confirm.get("writeback_committed", true))).is_false()
	assert_bool(bool(dup_skip.get("ok", true))).is_false()
	assert_bool(bool(dup_skip.get("writeback_committed", true))).is_false()
	assert_bool(bool(dup_skip_all.get("ok", true))).is_false()
	assert_bool(bool(dup_skip_all.get("writeback_committed", true))).is_false()
	assert_bool(bool(dup_return.get("transition_committed", true))).is_false()
	assert_int(int(dup_return.get("total_transitions", 0))).is_equal(1)

	await get_tree().process_frame
	assert_int(_deck_ids().size()).is_equal(deck_before.size() + 1)
	assert_int(_run_gold()).is_equal(gold_before + expected_gold)
	assert_int(int(_main.call("GetMapRouteCompletedNodeCountForTest"))).is_equal(1)
	var final_snapshot := bridge.call("GetImmutableSceneSnapshot", context_id) as Dictionary
	assert_int(int(final_snapshot.get("route_transition_count", 0))).is_equal(1)
	assert_int(int(final_snapshot.get("claim_writeback_count", 0))).is_equal(2)
	assert_int(int(final_snapshot.get("skip_writeback_count", -1))).is_equal(0)


func test_boss_encounter_reward_skip_all_routes_to_settlement_once() -> void:
	var reward := await _enter_reward("boss-01", "boss")
	var adapter: Node = reward.call("GetThinAdapter")
	var context_id := str(_main.call("GetActiveRewardContextId"))
	var bridge = _main.call("GetRewardSessionBridge")
	var deck_before := _deck_ids()

	var skip_all_button := reward.get_node("RootMargin/VBox/RewardActions/SkipAllButton") as Button
	assert_object(skip_all_button).is_not_null()
	skip_all_button.emit_signal("pressed")

	assert_str(_scene_path()).is_equal(SETTLEMENT_SCENE)
	assert_int(int(_main.call("GetMapRouteCompletedNodeCountForTest"))).is_equal(1)
	assert_array(_deck_ids()).is_equal(deck_before)

	var dup_skip_all := adapter.call("OnSkipAllPressed") as Dictionary
	var dup_return := adapter.call("OnRouteReturnRequested") as Dictionary
	assert_bool(bool(dup_skip_all.get("ok", true))).is_false()
	assert_bool(bool(dup_return.get("transition_committed", true))).is_false()
	assert_int(int(dup_return.get("total_transitions", 0))).is_equal(1)

	await get_tree().process_frame
	var final_snapshot := bridge.call("GetImmutableSceneSnapshot", context_id) as Dictionary
	assert_bool(bool(final_snapshot.get("is_boss_encounter", false))).is_true()
	assert_int(int(final_snapshot.get("route_transition_count", 0))).is_equal(1)
	assert_int(int(_main.call("GetMapRouteCompletedNodeCountForTest"))).is_equal(1)


func test_missing_or_mistyped_native_control_fails_closed_without_fake_nodes() -> void:
	var missing_scene: Control = auto_free(REWARD_PACKED.instantiate() as Control)
	var confirm_node: Node = missing_scene.get_node("VBox/Actions/ConfirmButton")
	confirm_node.get_parent().remove_child(confirm_node)
	confirm_node.free()

	var missing_adapter: Node = auto_free(THIN_ADAPTER_SCRIPT.new())
	var bridge = SESSION_BRIDGE_SCRIPT.new()
	var bind_missing := bool(missing_adapter.call("BindScene", missing_scene, bridge, null, "ctx:missing"))
	assert_bool(bind_missing).is_false()
	assert_bool(bool(missing_adapter.get("IsBindingValid"))).is_false()
	assert_bool(str(missing_adapter.get("BindingErrorCode")).begins_with("missing_control:")).is_true()
	assert_object(missing_scene.get_node_or_null("VBox/Actions/ConfirmButton")).is_null()
	var missing_confirm := missing_adapter.call("OnConfirmPressed") as Dictionary
	assert_bool(bool(missing_confirm.get("ok", true))).is_false()

	var mistyped_scene: Control = auto_free(REWARD_PACKED.instantiate() as Control)
	var skip_node: Node = mistyped_scene.get_node("VBox/Actions/SkipButton")
	var actions_parent: Node = skip_node.get_parent()
	actions_parent.remove_child(skip_node)
	skip_node.free()
	var wrong_label := Label.new()
	wrong_label.name = "SkipButton"
	actions_parent.add_child(wrong_label)

	var mistyped_adapter: Node = auto_free(THIN_ADAPTER_SCRIPT.new())
	var bind_mistyped := bool(mistyped_adapter.call("BindScene", mistyped_scene, bridge, null, "ctx:mistyped"))
	assert_bool(bind_mistyped).is_false()
	assert_bool(bool(mistyped_adapter.get("IsBindingValid"))).is_false()
	assert_bool(str(mistyped_adapter.get("BindingErrorCode")).begins_with("control_type_mismatch:")).is_true()
	var mistyped_confirm := mistyped_adapter.call("OnConfirmPressed") as Dictionary
	assert_bool(bool(mistyped_confirm.get("ok", true))).is_false()


func test_post_exit_tree_adapter_calls_fail_closed() -> void:
	var reward := await _enter_reward("combat-01", "combat")
	var adapter: Node = reward.call("GetThinAdapter")
	assert_object(adapter).is_not_null()
	assert_bool(bool(adapter.get("IsBindingValid"))).is_true()
	assert_bool(bool(adapter.get("IsLifecycleEnded"))).is_false()

	reward.remove_child(adapter)
	auto_free(adapter)
	assert_bool(bool(adapter.get("IsLifecycleEnded"))).is_true()

	var post_exit_result := adapter.call("OnConfirmPressed") as Dictionary
	assert_bool(bool(post_exit_result.get("ok", true))).is_false()
	assert_str(str(post_exit_result.get("error_code", ""))).is_equal("adapter_lifecycle_ended")


func test_native_skip_button_skips_card_choice_with_zero_deck_writeback_and_returns_to_map() -> void:
	var reward := await _enter_reward("combat-01", "combat")
	var adapter: Node = reward.call("GetThinAdapter")
	var context_id := str(_main.call("GetActiveRewardContextId"))
	var bridge = _main.call("GetRewardSessionBridge")
	var deck_before := _deck_ids()
	var gold_before := _run_gold()
	var entries := reward.call("GetVisibleRewardEntriesForTest") as Array
	var expected_gold := 0
	for entry in entries:
		if str((entry as Dictionary).get("reward_type", "")) == "gold":
			expected_gold = int(((entry as Dictionary).get("config", {}) as Dictionary).get("amount", 0))
	assert_int(expected_gold).is_greater(0)

	var skip_button := reward.get_node("VBox/Actions/SkipButton") as Button
	assert_object(skip_button).is_not_null()
	assert_bool(skip_button.disabled).is_false()
	skip_button.emit_signal("pressed")

	assert_array(_deck_ids()).is_equal(deck_before)
	assert_str(_scene_path()).is_equal(REWARD_SCENE)
	assert_str(str(adapter.get("FeedbackText"))).is_equal("Reward skipped.")

	var remaining_entries := reward.call("GetVisibleRewardEntriesForTest") as Array
	assert_int(remaining_entries.size()).is_equal(1)
	assert_str(str((remaining_entries[0] as Dictionary).get("reward_type", ""))).is_equal("gold")

	var gold_row_button := _find_reward_row_button(reward, "gold")
	assert_object(gold_row_button).is_not_null()
	gold_row_button.emit_signal("pressed")

	assert_str(_scene_path()).is_equal(MAP_SCENE)
	assert_array(_deck_ids()).is_equal(deck_before)
	assert_int(_run_gold()).is_equal(gold_before + expected_gold)
	assert_int(int(_main.call("GetMapRouteCompletedNodeCountForTest"))).is_equal(1)

	var final_snapshot := bridge.call("GetImmutableSceneSnapshot", context_id) as Dictionary
	assert_str(str(final_snapshot.get("settlement_status", ""))).is_equal("Skipped")
	assert_int(int(final_snapshot.get("committed_writeback_count", -1))).is_equal(1)
	assert_int(int(final_snapshot.get("skip_writeback_count", 0))).is_equal(1)
	assert_int(int(final_snapshot.get("claim_writeback_count", 0))).is_equal(1)
	assert_int(int(final_snapshot.get("route_transition_count", 0))).is_equal(1)


func test_multi_entry_overlay_claim_blocks_partial_route_escape_and_skips_secondary_rare_choice() -> void:
	var reward := await _enter_reward("combat-02", "combat")
	var adapter: Node = reward.call("GetThinAdapter")
	var deck_before := _deck_ids()
	var gold_before := _run_gold()
	var overlay := reward.get_node("CardChoiceOverlay") as Control
	var grid := reward.get_node("CardChoiceOverlay/Shell/ChoiceVBox/ChoiceScroll/ChoiceGrid") as GridContainer
	var overlay_skip := reward.get_node("CardChoiceOverlay/Shell/ChoiceVBox/ChoiceActions/SkipButton") as Button

	assert_int((reward.call("GetVisibleRewardEntriesForTest") as Array).size()).is_equal(4)
	assert_bool(overlay.visible).is_false()

	var closed_skip := adapter.call("OnOverlaySkipPressed") as Dictionary
	assert_bool(bool(closed_skip.get("ok", true))).is_false()
	assert_str(str(closed_skip.get("error_code", ""))).is_equal("overlay_not_open")
	assert_int((reward.call("GetVisibleRewardEntriesForTest") as Array).size()).is_equal(4)

	var common_row_button := _find_reward_row_button(reward, "common")
	assert_object(common_row_button).is_not_null()
	common_row_button.emit_signal("pressed")
	assert_bool(overlay.visible).is_true()
	assert_int(grid.get_child_count()).is_greater(0)

	var primary_card_button := grid.get_child(0) as Button
	assert_object(primary_card_button).is_not_null()
	primary_card_button.emit_signal("pressed")

	assert_bool(overlay.visible).is_false()
	assert_str(_scene_path()).is_equal(REWARD_SCENE)
	assert_int(_deck_ids().size()).is_equal(deck_before.size() + 1)
	assert_int((reward.call("GetVisibleRewardEntriesForTest") as Array).size()).is_equal(3)

	var partial_return := adapter.call("OnRouteReturnRequested") as Dictionary
	assert_bool(bool(partial_return.get("ok", true))).is_false()
	assert_bool(bool(partial_return.get("transition_committed", true))).is_false()
	assert_str(str(partial_return.get("error_code", ""))).is_equal("UNSETTLED_ROUTE_TRANSITION_BLOCKED")
	assert_str(str(partial_return.get("scene_path", ""))).is_equal(REWARD_SCENE)
	assert_str(_scene_path()).is_equal(REWARD_SCENE)

	var rare_snap := adapter.call("GetImmutableSnapshotForView") as Dictionary
	assert_int(int(rare_snap.get("selected_index", -2))).is_equal(-1)
	var rare_order := rare_snap.get("display_order", []) as Array
	assert_int(rare_order.size()).is_greater(0)
	assert_bool(str(rare_order[0]).begins_with("rare_card_choice:")).is_true()

	var rare_row_button := _find_reward_row_button(reward, "rare")
	assert_object(rare_row_button).is_not_null()
	rare_row_button.emit_signal("pressed")
	assert_bool(overlay.visible).is_true()

	overlay_skip.emit_signal("pressed")
	assert_bool(overlay.visible).is_false()
	assert_str(_scene_path()).is_equal(REWARD_SCENE)
	assert_int(_deck_ids().size()).is_equal(deck_before.size() + 1)
	assert_int((reward.call("GetVisibleRewardEntriesForTest") as Array).size()).is_equal(2)

	var closed_skip_after := adapter.call("OnOverlaySkipPressed") as Dictionary
	assert_bool(bool(closed_skip_after.get("ok", true))).is_false()
	assert_str(str(closed_skip_after.get("error_code", ""))).is_equal("overlay_not_open")

	var gold_row_button := _find_reward_row_button(reward, "gold")
	assert_object(gold_row_button).is_not_null()
	gold_row_button.emit_signal("pressed")
	assert_str(_scene_path()).is_equal(REWARD_SCENE)
	assert_int(_run_gold()).is_greater(gold_before)

	var remaining_row_button := _find_reward_row_button(reward, "")
	assert_object(remaining_row_button).is_not_null()
	remaining_row_button.emit_signal("pressed")
	assert_str(_scene_path()).is_equal(MAP_SCENE)
	assert_int(int(_main.call("GetMapRouteCompletedNodeCountForTest"))).is_equal(1)
