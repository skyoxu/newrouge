extends Control

const THIN_ADAPTER_SCRIPT := preload("res://Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs")
const SESSION_BRIDGE_SCRIPT := preload("res://Game.Godot/Scripts/Reward/RewardProductionSessionBridge.cs")

var _thin_adapter: Node = null
var _standalone_bridge = null

func _ready() -> void:
	_thin_adapter = THIN_ADAPTER_SCRIPT.new()
	_thin_adapter.name = "RewardSceneThinAdapter"
	add_child(_thin_adapter)

	var main := _resolve_main_controller()
	var bridge = null
	var context_id := ""
	if main != null:
		bridge = main.call("GetRewardSessionBridge")
		if main.has_method("EnsureActiveRewardSession"):
			context_id = str(main.call("EnsureActiveRewardSession")).strip_edges()
		elif main.has_method("GetActiveRewardContextId"):
			context_id = str(main.call("GetActiveRewardContextId")).strip_edges()

	if bridge == null:
		_standalone_bridge = SESSION_BRIDGE_SCRIPT.new()
		bridge = _standalone_bridge
	if context_id.is_empty():
		context_id = "standalone:reward"

	_thin_adapter.call("BindScene", self, bridge, main, context_id)

func GetThinAdapter() -> Node:
	return _thin_adapter

func _resolve_main_controller() -> Node:
	var current: Node = get_parent()
	while current != null:
		if current.has_method("GetRewardSessionBridge"):
			return current
		current = current.get_parent()
	var tree := get_tree()
	if tree != null and tree.root != null:
		var candidate := tree.root.find_child("Main", false, false)
		if candidate != null and candidate.has_method("GetRewardSessionBridge"):
			return candidate
	return null

# ---------------------------------------------------------------------------
# Isolated test-only helpers delegating exclusively to RewardSceneThinAdapter
# ---------------------------------------------------------------------------

func GetOfferSourceForTest() -> String:
	if _thin_adapter == null:
		return ""
	return str(_thin_adapter.call("GetOfferSourceForView")).strip_edges()

func GetOfferedCardIdsForTest() -> Array[String]:
	var ids: Array[String] = []
	if _thin_adapter == null:
		return ids
	var raw = _thin_adapter.call("GetOfferedCardIdsForView")
	if typeof(raw) != TYPE_ARRAY:
		return ids
	for item in raw:
		ids.append(str(item).strip_edges())
	return ids

func GetVisibleRewardEntriesForTest() -> Array[Dictionary]:
	var entries: Array[Dictionary] = []
	if _thin_adapter == null:
		return entries
	var raw = _thin_adapter.call("GetVisibleRewardEntriesForView")
	if typeof(raw) != TYPE_ARRAY:
		return entries
	for item in raw:
		if typeof(item) == TYPE_DICTIONARY:
			entries.append((item as Dictionary).duplicate(true))
	return entries

func GetCardCountForTest() -> int:
	return GetOfferedCardIdsForTest().size()

func GetVisibleCardSlotCountForTest() -> int:
	if _thin_adapter == null:
		return 0
	return int(_thin_adapter.call("GetVisibleCardSlotCountForView"))

func GetSelectedIndexForTest() -> int:
	if _thin_adapter == null:
		return -1
	return int(_thin_adapter.get("SelectedCandidateIndex"))

func CanConfirmSelectedForTest(index: int) -> bool:
	if _thin_adapter == null:
		return false
	return bool(_thin_adapter.call("CanConfirmSelected", index))

func IsLockedForTest() -> bool:
	if _thin_adapter == null:
		return false
	return bool(_thin_adapter.get("IsLocked"))

func GetFeedbackForTest() -> String:
	if _thin_adapter == null:
		return ""
	return str(_thin_adapter.get("FeedbackText"))

func ShowLockedFeedbackForTest() -> void:
	if _thin_adapter == null:
		return
	_thin_adapter.call("ShowLockedFeedback")

func SelectChoiceForTest(index: int) -> bool:
	if _thin_adapter == null:
		return false
	var res = _thin_adapter.call("OnSelectCandidate", index)
	return typeof(res) == TYPE_DICTIONARY and bool((res as Dictionary).get("ok", false))

func ConfirmSelectedForTest() -> bool:
	if _thin_adapter == null:
		return false
	var res = _thin_adapter.call("ConfirmSelectedCard", true)
	return typeof(res) == TYPE_DICTIONARY and bool((res as Dictionary).get("ok", false))

func SkipForTest() -> bool:
	if _thin_adapter == null:
		return false
	var res = _thin_adapter.call("OnSkipPressed")
	return typeof(res) == TYPE_DICTIONARY and bool((res as Dictionary).get("ok", false))

func RefreshLocaleForTest() -> void:
	if _thin_adapter == null:
		return
	_thin_adapter.call("RefreshLocaleOnly")

func SetLocaleForTest(locale: String) -> void:
	if _thin_adapter == null:
		return
	_thin_adapter.call("SetLocaleAndRefresh", locale)
