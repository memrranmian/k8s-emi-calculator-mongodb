# Stage 1: Slim Node.js base
FROM node:20-alpine

# Set non-root working environment
WORKDIR /usr/src/app

# Install dependencies first (leverages Docker cache layer)
COPY package*.json ./
RUN npm ci --only=production

# Copy application source code
COPY . .

# Run as non-root user (node user is built into official node alpine image)
USER node

# Expose port 80
EXPOSE 80

# Environment variables
ENV PORT=80
ENV NODE_ENV=production

# Start application
CMD ["node", "server.js"]
