from datetime import datetime, time, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

import streamlit as st

from db.fhir_appointment import search_appointments, get_appointment, create_appointment, update_appointment
from db.fhir_patient import search_patients
from db.fhir_practitioner import search_practitioners


STOCKHOLM = ZoneInfo("Europe/Stockholm")


def schedule(day, clock, minutes):
    if day is None or clock is None or type(minutes) is not int or not 1 <= minutes <= 1440:
        raise ValueError("Choose a date, start time, and duration from 1 to 1440 minutes.")
    naive = datetime.combine(day, clock).replace(tzinfo=None)
    candidates = set()
    for fold in (0, 1):
        candidate = naive.replace(tzinfo=STOCKHOLM, fold=fold)
        utc = candidate.astimezone(timezone.utc)
        if utc.astimezone(STOCKHOLM).replace(tzinfo=None) == naive:
            candidates.add(utc)
    if len(candidates) != 1:
        raise ValueError("This Stockholm time is ambiguous or nonexistent due to daylight saving. Choose another time.")
    start = candidates.pop()
    return start, start + timedelta(minutes=minutes)


def clear_create():
    st.session_state.pop("appt_create_preview", None)


def clear_update():
    for key in ("appt_loaded", "appt_update_preview", "appt_edit_date", "appt_edit_time", "appt_edit_duration"):
        st.session_state.pop(key, None)


def cached(key, loader):
    if key not in st.session_state:
        try:
            st.session_state[key] = loader()
        except (ValueError, RuntimeError):
            st.session_state[key] = None
    if st.session_state[key] is None:
        st.error("Could not load project resources. Refresh to retry.")
    return st.session_state[key] or {}


def readable_schedule(start, end):
    if isinstance(start, str):
        start = datetime.fromisoformat(start.replace("Z", "+00:00"))
    if isinstance(end, str):
        end = datetime.fromisoformat(end.replace("Z", "+00:00"))
    start, end = start.astimezone(STOCKHOLM), end.astimezone(STOCKHOLM)
    dates = start.strftime("%Y-%m-%d")
    if start.date() != end.date():
        dates += " – " + end.strftime("%Y-%m-%d")
    return dates, f"{start:%H:%M} – {end:%H:%M}"


def show_schedule(start, end):
    dates, times = readable_schedule(start, end)
    st.write("**Schedule:**", f"{dates}, {times}")


st.title("FHIR Appointments")
st.caption("All appointment times are shown in Europe/Stockholm local time.")
st.warning("Shared KTH HAPI FHIR server: use only your own synthetic project resources. Tags are not access control. No automatic writes or retries.")
st.caption("All input times use Europe/Stockholm. Ambiguous and nonexistent daylight-saving times are rejected. Duration is elapsed minutes.")
if st.button("Refresh Appointments and Participants"):
    for key in ("appt_list", "appt_patients", "appt_practitioners"):
        st.session_state.pop(key, None)

list_container = st.container()
patients = cached("appt_patients", search_patients)
practitioners = cached("appt_practitioners", search_practitioners)
patient_ids = [entry["resource"]["id"] for entry in patients.get("entry", [])]
practitioner_ids = [entry["resource"]["id"] for entry in practitioners.get("entry", [])]

st.subheader("Create Appointment")
st.caption("Select project resource IDs from the loaded search pages. Previewing does not send a POST.")
with st.form("appt_create_form"):
    patient = st.selectbox("Patient FHIR ID", [None] + patient_ids)
    practitioner = st.selectbox("Practitioner FHIR ID", [None] + practitioner_ids)
    day = st.date_input("Booking date", value=datetime.now(STOCKHOLM).date())
    clock = st.time_input("Booking start time", value=time(10))
    duration = st.number_input("Booking duration (minutes)", min_value=1, max_value=1440, value=30, step=1)
    preview_create = st.form_submit_button("Preview Booking")
if preview_create:
    old = st.session_state.get("appt_create_preview")
    if old and old.get("attempted"):
        st.error("A write was already attempted. Review the Appointment list before starting a new booking; do not blindly retry.")
    else:
        clear_create()
        try:
            if patient not in patient_ids or practitioner not in practitioner_ids:
                raise ValueError("Explicitly select both project participants.")
            start, end = schedule(day, clock, duration)
            st.session_state["appt_create_preview"] = {
                "patient": patient, "practitioner": practitioner,
                "start": start, "end": end, "token": str(uuid4()), "attempted": False,
            }
        except ValueError as error:
            st.error(str(error))

preview = st.session_state.get("appt_create_preview")
if preview:
    st.write("**Preview Patient reference:**", f"Patient/{preview['patient']}")
    st.write("**Preview Practitioner reference:**", f"Practitioner/{preview['practitioner']}")
    show_schedule(preview["start"], preview["end"])
    st.caption("Confirmation applies to this saved preview. Submit Preview Booking again to apply edited form fields.")
    if st.button("Confirm Create Appointment", disabled=preview["attempted"]):
        preview["attempted"] = True
        try:
            created = create_appointment(preview["patient"], preview["practitioner"], preview["start"], preview["end"], booking_identifier=preview["token"])
            clear_create()
            st.session_state.pop("appt_list", None)
            st.success(f"Appointment confirmed. ID: {created['id']}")
        except (ValueError, RuntimeError):
            st.error("Creation failed or its outcome is uncertain. The booking identifier is retained and further submission is blocked. Check existing bookings before any new attempt.")

st.divider()
st.subheader("Reschedule Appointment")
appointment_id = st.text_input("Exact Appointment FHIR ID", key="appt_id", on_change=clear_update)
if st.button("Preview / Load Appointment"):
    clear_update()
    try:
        loaded = get_appointment(appointment_id)
        version = loaded.get("meta", {}).get("versionId")
        if loaded["status"] != "booked" or not isinstance(version, str) or not version:
            raise ValueError()
        start = datetime.fromisoformat(loaded["start"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(loaded["end"].replace("Z", "+00:00"))
        minutes = (end - start).total_seconds() / 60
        if not minutes.is_integer() or not 1 <= minutes <= 1440:
            raise ValueError()
        st.session_state["appt_loaded"] = loaded
        local = start.astimezone(STOCKHOLM)
        st.session_state["appt_edit_date"] = local.date()
        st.session_state["appt_edit_time"] = local.time().replace(tzinfo=None)
        st.session_state["appt_edit_duration"] = int(minutes)
    except (ValueError, RuntimeError):
        st.error("Could not load a booked project Appointment with a usable version and schedule.")

loaded = st.session_state.get("appt_loaded")
if loaded and loaded["id"] == appointment_id:
    st.write("**Loaded Appointment ID:**", loaded["id"])
    st.write("**Previewed version:**", loaded["meta"]["versionId"])
    st.write("**Current booking:**")
    show_schedule(loaded["start"], loaded["end"])
    with st.form("appt_update_form"):
        new_day = st.date_input("New date", key="appt_edit_date")
        new_clock = st.time_input("New start time", key="appt_edit_time")
        new_duration = st.number_input("New duration (minutes)", min_value=1, max_value=1440, step=1, key="appt_edit_duration")
        preview_update = st.form_submit_button("Preview Reschedule")
    if preview_update:
        st.session_state.pop("appt_update_preview", None)
        try:
            start, end = schedule(new_day, new_clock, new_duration)
            st.session_state["appt_update_preview"] = {"start": start, "end": end, "attempted": False}
        except ValueError as error:
            st.error(str(error))
    update = st.session_state.get("appt_update_preview")
    if update:
        show_schedule(update["start"], update["end"])
        st.caption("Confirmation applies to this saved reschedule preview.")
        if st.button("Confirm Reschedule", disabled=update["attempted"]):
            update["attempted"] = True
            try:
                updated = update_appointment(loaded["id"], update["start"], update["end"], loaded["meta"]["versionId"])
                st.session_state.pop("appt_loaded", None)
                st.session_state.pop("appt_update_preview", None)
                st.session_state.pop("appt_list", None)
                st.success(f"Appointment rescheduled. ID: {updated['id']}")
            except (ValueError, RuntimeError):
                st.session_state.pop("appt_loaded", None)
                st.session_state.pop("appt_update_preview", None)
                st.error("Rescheduling failed or its outcome is uncertain. Reload and review the Appointment before another attempt.")

with list_container:
    st.subheader("Appointment List")
    st.caption("One search page only (up to 20 Appointments); not all server results are necessarily loaded.")
    bundle = cached("appt_list", search_appointments)
    rows = []
    for entry in bundle.get("entry", []):
        resource = entry["resource"]
        dates, times = readable_schedule(resource["start"], resource["end"])
        rows.append({"FHIR ID": resource["id"], "Status": resource["status"], "Date": dates, "Time": times,
                     "Participant references": ", ".join(p["actor"]["reference"] for p in resource["participant"])})
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info("No Appointments in the loaded page.")
