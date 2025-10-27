from flask import Flask, render_template, request, redirect, url_for, session, flash
from pymongo import MongoClient
from bson.objectid import ObjectId
from datetime import datetime, timedelta
import bcrypt
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'ayur-secret-key')

# MongoDB connection
client = MongoClient(os.getenv('MONGODB_URI', 'mongodb://localhost:27017/ayur'))
db = client.ayur

# Collections
users = db.users
doctors = db.doctors
appointments = db.appointments
treatments = db.treatments

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user_type = request.form['user_type']
        
        if user_type == 'patient':
            user = users.find_one({'email': email})
        else:
            user = doctors.find_one({'email': email})
        
        if user and bcrypt.checkpw(password.encode('utf-8'), user['password']):
            session['user_id'] = str(user['_id'])
            session['user_type'] = user_type
            session['name'] = user['name']
            
            if user_type == 'patient':
                return redirect(url_for('patient_dashboard'))
            else:
                return redirect(url_for('doctor_dashboard'))
        else:
            flash('Invalid email or password')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        user_type = request.form['user_type']
        
        # Check if user already exists
        if users.find_one({'email': email}) or doctors.find_one({'email': email}):
            flash('Email already registered')
            return redirect(url_for('register'))
        
        hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        
        if user_type == 'patient':
            user_data = {
                'name': name,
                'email': email,
                'password': hashed,
                'created_at': datetime.now()
            }
            users.insert_one(user_data)
        else:
            # For doctors, we might need additional fields
            doctor_data = {
                'name': name,
                'email': email,
                'password': hashed,
                'specialization': request.form.get('specialization', 'Panchakarma'),
                'created_at': datetime.now()
            }
            doctors.insert_one(doctor_data)
        
        flash('Registration successful. Please login.')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/debug/doctor')
def debug_doctor():
    if 'user_id' not in session or session['user_type'] != 'doctor':
        return redirect(url_for('login'))
    
    # Get current doctor
    doctor = doctors.find_one({'_id': ObjectId(session['user_id'])})
    
    # Get all appointments for this doctor
    doctor_appointments = list(appointments.find({'doctor_id': session['user_id']}))
    
    # Get all appointments in the system
    all_appointments = list(appointments.find({}))
    
    # Get all doctors
    all_doctors = list(doctors.find({}))
    
    debug_info = {
        'doctor': doctor,
        'doctor_id_in_session': session['user_id'],
        'doctor_appointments_count': len(doctor_appointments),
        'doctor_appointments': doctor_appointments,
        'all_appointments_count': len(all_appointments),
        'all_doctors_count': len(all_doctors),
        'all_doctors': all_doctors
    }
    
    return render_template('debug_doctor.html', debug_info=debug_info)

@app.route('/patient/dashboard')
def patient_dashboard():
    if 'user_id' not in session or session['user_type'] != 'patient':
        return redirect(url_for('login'))
    
    user_appointments = list(appointments.find({'patient_id': session['user_id']}))
    
    # Convert ObjectId to string for each appointment
    for appointment in user_appointments:
        appointment['_id'] = str(appointment['_id'])
        if 'doctor_id' in appointment:
            doctor = doctors.find_one({'_id': ObjectId(appointment['doctor_id'])})
            appointment['doctor_name'] = doctor['name'] if doctor else 'Unknown'
    
    return render_template('dashboard.html', appointments=user_appointments)

@app.route('/doctor/dashboard')
def doctor_dashboard():
    if 'user_id' not in session or session['user_type'] != 'doctor':
        return redirect(url_for('login'))
    
    # Get appointments for this specific doctor
    doctor_appointments = list(appointments.find({'doctor_id': session['user_id']}))
    
    # Convert ObjectId to string and get patient names
    appointments_list = []
    for appointment in doctor_appointments:
        appointment_data = {
            '_id': str(appointment['_id']),
            'date': appointment.get('date', 'N/A'),
            'time': appointment.get('time', 'N/A'),
            'treatment_type': appointment.get('treatment_type', 'N/A'),
            'notes': appointment.get('notes', ''),
            'status': appointment.get('status', 'pending')
        }
        
        # Get patient name
        if 'patient_id' in appointment:
            try:
                patient = users.find_one({'_id': ObjectId(appointment['patient_id'])})
                appointment_data['patient_name'] = patient['name'] if patient else 'Unknown Patient'
            except:
                appointment_data['patient_name'] = 'Unknown Patient'
        else:
            appointment_data['patient_name'] = 'Unknown Patient'
            
        appointments_list.append(appointment_data)
    
    return render_template('doctor_dashboard.html', appointments=appointments_list)


@app.route('/booking', methods=['GET', 'POST'])
def booking():
    if 'user_id' not in session or session['user_type'] != 'patient':
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        doctor_id = request.form['doctor']
        date = request.form['date']
        time = request.form['time']
        treatment_type = request.form['treatment_type']
        notes = request.form['notes']
        
        # Check for time collision
        existing_appointment = appointments.find_one({
            'doctor_id': doctor_id,
            'date': date,
            'time': time,
            'status': {'$ne': 'cancelled'}
        })
        
        if existing_appointment:
            flash('This time slot is already booked. Please choose another time.')
            return redirect(url_for('booking'))
        
        appointment_data = {
            'patient_id': session['user_id'],
            'doctor_id': doctor_id,  # This should match the doctor's ID in the database
            'date': date,
            'time': time,
            'treatment_type': treatment_type,
            'notes': notes,
            'status': 'pending',
            'created_at': datetime.now()
        }
        
        appointments.insert_one(appointment_data)
        flash('Appointment requested successfully!')
        return redirect(url_for('patient_dashboard'))
    
    # Get all doctors for the dropdown
    all_doctors = list(doctors.find({}))
    
    # Add some sample doctors if none exist (for testing)
    if not all_doctors:
        sample_doctors = [
            {
                'name': 'Rajesh Kumar',
                'specialization': 'Panchakarma',
                'email': 'dr.rajesh@ayursutra.com'
            },
            {
                'name': 'Priya Sharma',
                'specialization': 'Abhyanga Therapy',
                'email': 'dr.priya@ayursutra.com'
            }
        ]
        
        for doc in sample_doctors:
            # Check if doctor already exists
            if not doctors.find_one({'email': doc['email']}):
                hashed = bcrypt.hashpw('doctor123'.encode('utf-8'), bcrypt.gensalt())
                doc['password'] = hashed
                doc['created_at'] = datetime.now()
                doctors.insert_one(doc)
        
        # Reload doctors after adding sample data
        all_doctors = list(doctors.find({}))
    
    # Convert ObjectId to string for each doctor
    doctors_list = []
    for doctor in all_doctors:
        doctor_data = {
            '_id': str(doctor['_id']),  # This is crucial - we need to convert to string
            'name': doctor['name'],
            'specialization': doctor.get('specialization', 'Panchakarma')
        }
        doctors_list.append(doctor_data)
    
    return render_template('booking.html', doctors=doctors_list)

@app.route('/appointment/confirm/<appointment_id>')
def confirm_appointment(appointment_id):
    if 'user_id' not in session or session['user_type'] != 'doctor':
        return redirect(url_for('login'))
    
    appointments.update_one(
        {'_id': ObjectId(appointment_id), 'doctor_id': session['user_id']},
        {'$set': {'status': 'confirmed'}}
    )
    
    flash('Appointment confirmed successfully!')
    return redirect(url_for('doctor_dashboard'))

@app.route('/appointment/cancel/<appointment_id>')
def cancel_appointment(appointment_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    if session['user_type'] == 'patient':
        appointments.update_one(
            {'_id': ObjectId(appointment_id), 'patient_id': session['user_id']},
            {'$set': {'status': 'cancelled'}}
        )
    else:
        appointments.update_one(
            {'_id': ObjectId(appointment_id), 'doctor_id': session['user_id']},
            {'$set': {'status': 'cancelled'}}
        )
    
    flash('Appointment cancelled successfully!')
    
    if session['user_type'] == 'patient':
        return redirect(url_for('patient_dashboard'))
    else:
        return redirect(url_for('doctor_dashboard'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)