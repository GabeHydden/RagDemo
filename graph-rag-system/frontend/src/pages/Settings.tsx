import React, { useState, useEffect } from 'react';
import {
  Typography,
  Paper,
  Box,
  Button,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogContentText,
  DialogActions,
  TextField,
  Alert,
  CircularProgress,
  List,
  ListItem,
  ListItemText,
  Divider,
  Stack,
  Card,
  CardContent,
  Chip,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
} from '@mui/material';
import {
  DeleteForever,
  Warning,
  Storage,
  Hub,
  Description,
  Psychology,
  Refresh,
} from '@mui/icons-material';
import api from '../config/api';

interface SystemStats {
  nodes: Record<string, number>;
  relationships: number;
  storage: {
    backend: string;
    bucket: string;
  };
  database: {
    type: string;
    uri: string;
  };
}

const Settings: React.FC = () => {
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [confirmText, setConfirmText] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [stats, setStats] = useState<SystemStats | null>(null);
  const [loadingStats, setLoadingStats] = useState(true);
  const [environments, setEnvironments] = useState<any[]>([]);
  const [selectedEnvironment, setSelectedEnvironment] = useState<string>('');
  const [reprocessDialogOpen, setReprocessDialogOpen] = useState(false);
  const [reprocessing, setReprocessing] = useState(false);

  useEffect(() => {
    fetchStats();
    fetchEnvironments();
  }, []);

  const fetchEnvironments = async () => {
    try {
      const response = await api.get('/api/v1/environments/');
      setEnvironments(response.data);
    } catch (err) {
      console.error('Failed to fetch environments:', err);
    }
  };

  const fetchStats = async () => {
    setLoadingStats(true);
    try {
      const response = await api.get('/api/v1/settings/stats');
      setStats(response.data);
    } catch (err) {
      console.error('Failed to fetch stats:', err);
    } finally {
      setLoadingStats(false);
    }
  };

  const handleDeleteAll = async () => {
    if (confirmText !== 'DELETE ALL') {
      setError('Please type "DELETE ALL" to confirm');
      return;
    }

    setLoading(true);
    setError(null);
    setSuccess(null);

    try {
      const response = await api.delete('/api/v1/settings/clear-all');
      setSuccess(
        `Successfully deleted ${response.data.details.documents_deleted} documents and ${response.data.details.files_deleted} files.`
      );
      setDeleteDialogOpen(false);
      setConfirmText('');
      // Refresh stats
      await fetchStats();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to clear all data');
    } finally {
      setLoading(false);
    }
  };

  const getTotalNodes = () => {
    if (!stats) return 0;
    return Object.values(stats.nodes).reduce((sum, count) => sum + count, 0);
  };

  const handleReprocessConversations = async () => {
    if (!selectedEnvironment) {
      setError('Please select an environment');
      return;
    }

    setReprocessing(true);
    setError(null);
    setSuccess(null);

    try {
      const response = await api.post(`/api/v1/query/reprocess-environment/${selectedEnvironment}`);
      const data = response.data;
      
      setSuccess(
        `Successfully processed ${data.processed} conversations! ` +
        `Extracted ${data.total_concepts} concepts and ${data.total_relationships} relationships. ` +
        (data.reprocessed > 0 ? `${data.reprocessed} conversations were reprocessed with updated concepts.` : '')
      );
      setReprocessDialogOpen(false);
      setSelectedEnvironment('');
      // Refresh stats to show new nodes
      await fetchStats();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to reprocess conversations');
    } finally {
      setReprocessing(false);
    }
  };

  return (
    <Box>
      <Typography variant="h4" gutterBottom>
        Settings
      </Typography>

      {success && (
        <Alert severity="success" sx={{ mb: 2 }} onClose={() => setSuccess(null)}>
          {success}
        </Alert>
      )}

      {/* System Statistics */}
      <Paper sx={{ p: 3, mb: 3 }}>
        <Typography variant="h6" gutterBottom>
          System Statistics
        </Typography>
        {loadingStats ? (
          <Box display="flex" justifyContent="center" p={3}>
            <CircularProgress />
          </Box>
        ) : stats ? (
          <Stack spacing={3}>
            <Stack direction="row" spacing={3}>
              <Card sx={{ flex: 1 }}>
                <CardContent>
                  <Stack direction="row" alignItems="center" spacing={1}>
                    <Hub color="primary" />
                    <Typography variant="h6">{getTotalNodes()}</Typography>
                  </Stack>
                  <Typography variant="body2" color="text.secondary">
                    Total Nodes
                  </Typography>
                </CardContent>
              </Card>
              <Card sx={{ flex: 1 }}>
                <CardContent>
                  <Stack direction="row" alignItems="center" spacing={1}>
                    <Description color="primary" />
                    <Typography variant="h6">{stats.nodes.Document || 0}</Typography>
                  </Stack>
                  <Typography variant="body2" color="text.secondary">
                    Documents
                  </Typography>
                </CardContent>
              </Card>
              <Card sx={{ flex: 1 }}>
                <CardContent>
                  <Stack direction="row" alignItems="center" spacing={1}>
                    <Storage color="primary" />
                    <Typography variant="h6">{stats.relationships}</Typography>
                  </Stack>
                  <Typography variant="body2" color="text.secondary">
                    Relationships
                  </Typography>
                </CardContent>
              </Card>
            </Stack>

            <Box>
              <Typography variant="subtitle2" gutterBottom>
                Node Breakdown
              </Typography>
              <Stack direction="row" spacing={1} flexWrap="wrap">
                {Object.entries(stats.nodes).map(([type, count]) => (
                  <Chip
                    key={type}
                    label={`${type}: ${count}`}
                    size="small"
                    variant="outlined"
                  />
                ))}
              </Stack>
            </Box>

            <Divider />

            <Box>
              <Typography variant="subtitle2" gutterBottom>
                Storage Configuration
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Backend: {stats.storage.backend.toUpperCase()}
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Location: {stats.storage.bucket}
              </Typography>
            </Box>

            <Box>
              <Typography variant="subtitle2" gutterBottom>
                Database Configuration
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Type: {stats.database.type}
              </Typography>
              <Typography variant="body2" color="text.secondary">
                URI: {stats.database.uri}
              </Typography>
            </Box>
          </Stack>
        ) : (
          <Typography color="text.secondary">Failed to load statistics</Typography>
        )}
      </Paper>

      {/* API Configuration */}
      <Paper sx={{ p: 3, mb: 3 }}>
        <Typography variant="h6" gutterBottom>
          API Configuration
        </Typography>
        <List>
          <ListItem>
            <ListItemText primary="OpenAI API" secondary="Connected" />
          </ListItem>
          <ListItem>
            <ListItemText primary="Anthropic API" secondary="Not configured" />
          </ListItem>
          <ListItem>
            <ListItemText primary="Vector Database" secondary="Pinecone - Connected" />
          </ListItem>
        </List>
      </Paper>

      {/* Conversation Learning */}
      <Paper sx={{ p: 3, mb: 3 }}>
        <Typography variant="h6" gutterBottom>
          Conversation Learning
        </Typography>
        <Typography variant="body2" color="text.secondary" paragraph>
          Reprocess conversation history for an environment to extract concepts and relationships
          and add them to the knowledge graph. This is useful if you had conversations before
          enabling the "Learn from Conversations" feature.
        </Typography>
        <Stack direction="row" alignItems="center" spacing={2}>
          <FormControl sx={{ minWidth: 300 }}>
            <InputLabel>Select Environment</InputLabel>
            <Select
              value={selectedEnvironment}
              onChange={(e) => setSelectedEnvironment(e.target.value)}
              label="Select Environment"
            >
              <MenuItem value="">
                <em>None</em>
              </MenuItem>
              {environments.map((env) => (
                <MenuItem key={env.id} value={env.id}>
                  {env.name}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          <Button
            variant="contained"
            startIcon={<Psychology />}
            onClick={() => setReprocessDialogOpen(true)}
            disabled={!selectedEnvironment}
          >
            Reprocess History
          </Button>
        </Stack>
      </Paper>

      {/* Danger Zone */}
      <Paper sx={{ p: 3, border: '2px solid', borderColor: 'error.main' }}>
        <Typography variant="h6" gutterBottom color="error">
          Danger Zone
        </Typography>
        <Typography variant="body2" color="text.secondary" paragraph>
          This action will permanently delete all documents, knowledge graphs, and associated files
          from storage. User accounts will be preserved. This action cannot be undone.
        </Typography>
        <Button
          variant="contained"
          color="error"
          startIcon={<DeleteForever />}
          onClick={() => setDeleteDialogOpen(true)}
          size="large"
        >
          Delete All Data
        </Button>
      </Paper>

      {/* Delete Confirmation Dialog */}
      <Dialog
        open={deleteDialogOpen}
        onClose={() => {
          if (!loading) {
            setDeleteDialogOpen(false);
            setConfirmText('');
            setError(null);
          }
        }}
        maxWidth="sm"
        fullWidth
      >
        <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <Warning color="error" />
          Confirm Delete All Data
        </DialogTitle>
        <DialogContent>
          <DialogContentText gutterBottom>
            This will permanently delete:
          </DialogContentText>
          <List dense>
            <ListItem>
              <ListItemText primary="• All uploaded documents" />
            </ListItem>
            <ListItem>
              <ListItemText primary="• All knowledge graph nodes and relationships" />
            </ListItem>
            <ListItem>
              <ListItemText primary="• All files from storage (S3/local)" />
            </ListItem>
            <ListItem>
              <ListItemText primary="• All environments (except default)" />
            </ListItem>
          </List>
          <DialogContentText sx={{ mt: 2, mb: 2 }}>
            User accounts will be preserved. This action cannot be undone.
          </DialogContentText>
          <TextField
            fullWidth
            label='Type "DELETE ALL" to confirm'
            value={confirmText}
            onChange={(e) => setConfirmText(e.target.value)}
            disabled={loading}
            error={!!error}
            helperText={error}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDeleteDialogOpen(false)} disabled={loading}>
            Cancel
          </Button>
          <Button
            onClick={handleDeleteAll}
            color="error"
            variant="contained"
            disabled={loading || confirmText !== 'DELETE ALL'}
          >
            {loading ? <CircularProgress size={24} /> : 'Delete Everything'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Reprocess Confirmation Dialog */}
      <Dialog
        open={reprocessDialogOpen}
        onClose={() => {
          if (!reprocessing) {
            setReprocessDialogOpen(false);
            setError(null);
          }
        }}
        maxWidth="sm"
        fullWidth
      >
        <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <Psychology color="primary" />
          Reprocess Conversation History
        </DialogTitle>
        <DialogContent>
          <DialogContentText gutterBottom>
            This will process all conversations in the selected environment to extract concepts
            and relationships and add them to the knowledge graph.
          </DialogContentText>
          {selectedEnvironment && (
            <Box sx={{ mt: 2 }}>
              <Typography variant="body2">
                <strong>Environment:</strong> {environments.find(e => e.id === selectedEnvironment)?.name}
              </Typography>
            </Box>
          )}
          <DialogContentText sx={{ mt: 2 }}>
            This process may take a few minutes depending on the number of conversations.
            Already processed conversations will be skipped.
          </DialogContentText>
          {error && (
            <Alert severity="error" sx={{ mt: 2 }}>
              {error}
            </Alert>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setReprocessDialogOpen(false)} disabled={reprocessing}>
            Cancel
          </Button>
          <Button
            onClick={handleReprocessConversations}
            color="primary"
            variant="contained"
            disabled={reprocessing || !selectedEnvironment}
            startIcon={reprocessing ? <CircularProgress size={20} color="inherit" /> : <Refresh />}
          >
            {reprocessing ? 'Processing...' : 'Start Reprocessing'}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default Settings;