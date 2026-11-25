require('dotenv').config();
const express = require('express');
const { MongoClient } = require('mongodb');
const os = require('os');
const path = require('path');

const app = express();
const PORT = process.env.PORT || 80;

// Read MongoDB connection string from MONGO_URL environment variable
const MONGO_URL = process.env.MONGO_URL;

let dbClient = null;
let calculationsCollection = null;

// Connect to MongoDB with automatic retry for Kubernetes startup ordering
async function connectToMongo() {
    if (!MONGO_URL) {
        console.warn('⚠️ WARNING: MONGO_URL environment variable is not defined.');
        return;
    }
    try {
        dbClient = new MongoClient(MONGO_URL, {
            serverSelectionTimeoutMS: 5000,
            connectTimeoutMS: 5000
        });
        await dbClient.connect();
        const db = dbClient.db('emidb');
        calculationsCollection = db.collection('calculations');
        console.log('✅ Connected to MongoDB successfully.');
    } catch (err) {
        console.error('❌ Failed to connect to MongoDB:', err.message, '- retrying in 3s...');
        dbClient = null;
        calculationsCollection = null;
        setTimeout(connectToMongo, 3000);
    }
}

connectToMongo();

// Helper to determine pod / host IP address
function getPodIP() {
    const interfaces = os.networkInterfaces();
    for (const name of Object.keys(interfaces)) {
        for (const iface of interfaces[name]) {
            // Find first non-internal IPv4 address
            if (iface.family === 'IPv4' && !iface.internal) {
                return iface.address;
            }
        }
    }
    return '127.0.0.1';
}

// Middleware
app.use(express.json());
app.use(express.urlencoded({ extended: true }));
app.use(express.static(path.join(__dirname, 'public')));

// 1. GET /health: returns HTTP 200 only when the app can reach MongoDB (used as Kubernetes readiness/liveness probe)
app.get('/health', async (req, res) => {
    try {
        if (!dbClient) {
            return res.status(503).json({ status: 'unhealthy', error: 'MongoDB client not initialized' });
        }
        // Ping MongoDB admin command
        await dbClient.db('admin').command({ ping: 1 });
        return res.status(200).json({ status: 'healthy', database: 'connected' });
    } catch (err) {
        return res.status(503).json({ status: 'unhealthy', error: err.message });
    }
});

// 2. POST /api/emi: accepts P, rate, n, computes EMI, saves to MongoDB, returns calculations + pod info
app.post('/api/emi', async (req, res) => {
    try {
        const principal = parseFloat(req.body.principal ?? req.body.P);
        const rate = parseFloat(req.body.rate);
        const months = parseInt(req.body.months ?? req.body.n, 10);

        // Server-side validation: positive numbers only
        if (isNaN(principal) || principal <= 0) {
            return res.status(400).json({ error: 'Principal amount (P) must be a positive number.' });
        }
        if (isNaN(rate) || rate <= 0) {
            return res.status(400).json({ error: 'Annual interest rate must be a positive number.' });
        }
        if (isNaN(months) || months <= 0 || !Number.isInteger(months)) {
            return res.status(400).json({ error: 'Tenure in months (n) must be a positive whole integer.' });
        }

        // EMI Formula:
        // r = monthly rate = (annual rate / 12) / 100
        // EMI = [P * r * (1 + r)^n] / [(1 + r)^n - 1]
        const r = (rate / 12) / 100;
        const factor = Math.pow(1 + r, months);
        const emi = (principal * r * factor) / (factor - 1);
        const totalPayment = emi * months;
        const totalInterest = totalPayment - principal;

        // Pod information
        // Spec: read pod name from HOSTNAME env variable
        const podName = process.env.HOSTNAME || os.hostname() || 'unknown-pod';
        const podIP = getPodIP();

        // Round to 2 decimal places for storage and response
        const record = {
            principal: Number(principal.toFixed(2)),
            rate: Number(rate.toFixed(2)),
            months: months,
            emi: Number(emi.toFixed(2)),
            totalPayment: Number(totalPayment.toFixed(2)),
            totalInterest: Number(totalInterest.toFixed(2)),
            servedBy: {
                podName: podName,
                podIP: podIP
            },
            createdAt: new Date()
        };

        // Save to MongoDB collection 'calculations'
        if (calculationsCollection) {
            await calculationsCollection.insertOne(record);
        } else {
            console.warn('⚠️ Calculation not saved: MongoDB collection is not ready.');
        }

        return res.status(200).json({
            emi: record.emi,
            totalPayment: record.totalPayment,
            totalInterest: record.totalInterest,
            servedBy: record.servedBy,
            principal: record.principal,
            rate: record.rate,
            months: record.months
        });
    } catch (err) {
        console.error('Error in /api/emi:', err);
        return res.status(500).json({ error: 'Server calculation error: ' + err.message });
    }
});

// 3. GET /api/history: returns the last 10 calculations stored in MongoDB, newest first
app.get('/api/history', async (req, res) => {
    try {
        if (!calculationsCollection) {
            return res.status(503).json({ error: 'Database not available' });
        }

        const history = await calculationsCollection
            .find({}, { projection: { _id: 0 } })
            .sort({ createdAt: -1 })
            .limit(10)
            .toArray();

        return res.status(200).json(history);
    } catch (err) {
        console.error('Error in /api/history:', err);
        return res.status(500).json({ error: 'Failed to retrieve history: ' + err.message });
    }
});

// Start Express Server
app.listen(PORT, '0.0.0.0', () => {
    console.log(`🚀 Loan EMI Server listening on http://0.0.0.0:${PORT}`);
    console.log(`📡 Pod Hostname: ${process.env.HOSTNAME || os.hostname()}`);
    console.log(`📡 Pod IP: ${getPodIP()}`);
});
