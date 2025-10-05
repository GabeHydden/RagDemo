import React, { useState, useEffect } from 'react';
import {
  Typography,
  Paper,
  Button,
  Box,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  Grid,
  Card,
  CardContent,
  CardActions,
  IconButton,
  Chip,
  Alert,
  CircularProgress,
  Select,
  MenuItem,
  FormControl,
  InputLabel,
  FormHelperText,
  Tooltip,
  Slider,
  Switch,
  FormControlLabel,
} from '@mui/material';
import {
  Add as AddIcon,
  Edit as EditIcon,
  Delete as DeleteIcon,
  Settings as SettingsIcon,
  CleaningServices as CleanupIcon,
  AutoAwesome as AutoAwesomeIcon,
} from '@mui/icons-material';
import api from '../config/api';
import EnvironmentWizard from '../components/EnvironmentWizard';

interface Environment {
  id: string;
  name: string;
  description?: string;
  settings: {
    system_prompt?: string;
    temperature?: number;
    adherence_level?: number;
    inference_allowed?: boolean;
    search_depth?: number;
    chunk_limit?: number;
    relevance_threshold?: number;
    custom_instructions?: string;
    personality?: {
      tone?: string;
      formality?: number;
      verbosity?: number;
      use_examples?: boolean;
      use_analogies?: boolean;
    };
    response_constraints?: {
      citation_required?: boolean;
      confidence_threshold?: number;
      acknowledge_uncertainty?: boolean;
      avoid_speculation?: boolean;
    };
    [key: string]: any;
  };
  created_at: string;
  updated_at: string;
}

const Environments: React.FC = () => {
  const [environments, setEnvironments] = useState<Environment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [wizardOpen, setWizardOpen] = useState(false);
  const [editingEnvironment, setEditingEnvironment] = useState<Environment | null>(null);
  const [formData, setFormData] = useState<{
    name: string;
    description: string;
    system_prompt: string;
    temperature: number;
    adherence_level: number;
    inference_allowed: boolean;
    search_depth: number;
    chunk_limit: number;
    relevance_threshold: number;
    custom_instructions: string;
    tone: string;
    formality: number;
    verbosity: number;
    use_examples: boolean;
    use_analogies: boolean;
    citation_required: boolean;
    confidence_threshold: number;
    acknowledge_uncertainty: boolean;
    avoid_speculation: boolean;
    learn_from_conversations: boolean;
  }>({
    name: '',
    description: '',
    system_prompt: '',
    temperature: 0.7,
    adherence_level: 0.7,
    inference_allowed: true,
    search_depth: 2,
    chunk_limit: 10,
    relevance_threshold: 0.7,
    custom_instructions: '',
    // Personality
    tone: 'professional',
    formality: 0.7,
    verbosity: 0.5,
    use_examples: true,
    use_analogies: false,
    // Response constraints
    citation_required: true,
    confidence_threshold: 0.7,
    acknowledge_uncertainty: true,
    avoid_speculation: false,
    learn_from_conversations: true,
  });

  useEffect(() => {
    fetchEnvironments();
  }, []);

  const fetchEnvironments = async () => {
    try {
      setLoading(true);
      console.log('Fetching environments...');
      const response = await api.get('/api/v1/environments/');
      console.log('Environments fetched:', response.data);
      setEnvironments(response.data);
    } catch (err: any) {
      console.error('Failed to fetch environments:', err);
      setError(err.response?.data?.detail || 'Failed to fetch environments');
    } finally {
      setLoading(false);
    }
  };

  const handleCreate = async () => {
    try {
      setError('');
      const payload = {
        name: formData.name,
        description: formData.description,
        settings: {
          // Core settings
          system_prompt: formData.system_prompt,
          temperature: formData.temperature,
          adherence_level: formData.adherence_level,
          inference_allowed: formData.inference_allowed,
          search_depth: formData.search_depth,
          chunk_limit: formData.chunk_limit,
          relevance_threshold: formData.relevance_threshold,
          custom_instructions: formData.custom_instructions,
          // Personality object
          personality: {
            tone: formData.tone,
            formality: formData.formality,
            verbosity: formData.verbosity,
            use_examples: formData.use_examples,
            use_analogies: formData.use_analogies,
          },
          // Response constraints object
          response_constraints: {
            citation_required: formData.citation_required,
            confidence_threshold: formData.confidence_threshold,
            acknowledge_uncertainty: formData.acknowledge_uncertainty,
            avoid_speculation: formData.avoid_speculation,
          },
        },
      };

      await api.post('/api/v1/environments/', payload);
      setCreateDialogOpen(false);
      resetForm();
      fetchEnvironments();
    } catch (err: any) {
      console.error('Create environment error:', err.response?.data);
      const errorMessage = typeof err.response?.data?.detail === 'string' 
        ? err.response.data.detail 
        : err.response?.data?.detail?.[0]?.msg || 'Failed to create environment';
      setError(errorMessage);
    }
  };

  const handleUpdate = async () => {
    if (!editingEnvironment) return;

    try {
      setError('');
      const payload = {
        name: formData.name,
        description: formData.description,
        settings: {
          // Core settings
          system_prompt: formData.system_prompt,
          temperature: formData.temperature,
          adherence_level: formData.adherence_level,
          inference_allowed: formData.inference_allowed,
          search_depth: formData.search_depth,
          chunk_limit: formData.chunk_limit,
          relevance_threshold: formData.relevance_threshold,
          custom_instructions: formData.custom_instructions,
          // Personality object
          personality: {
            tone: formData.tone,
            formality: formData.formality,
            verbosity: formData.verbosity,
            use_examples: formData.use_examples,
            use_analogies: formData.use_analogies,
          },
          // Response constraints object
          response_constraints: {
            citation_required: formData.citation_required,
            confidence_threshold: formData.confidence_threshold,
            acknowledge_uncertainty: formData.acknowledge_uncertainty,
            avoid_speculation: formData.avoid_speculation,
          },
        },
      };

      await api.put(`/api/v1/environments/${editingEnvironment.id}`, payload);
      setEditingEnvironment(null);
      resetForm();
      fetchEnvironments();
    } catch (err: any) {
      console.error('Update environment error:', err.response?.data);
      const errorMessage = typeof err.response?.data?.detail === 'string' 
        ? err.response.data.detail 
        : err.response?.data?.detail?.[0]?.msg || 'Failed to update environment';
      setError(errorMessage);
    }
  };

  const handleDelete = async (id: string) => {
    if (!window.confirm('Are you sure you want to delete this environment?')) {
      return;
    }

    try {
      await api.delete(`/api/v1/environments/${id}`);
      fetchEnvironments();
    } catch (err: any) {
      console.error('Delete environment error:', err.response?.data);
      const errorMessage = typeof err.response?.data?.detail === 'string' 
        ? err.response.data.detail 
        : err.response?.data?.detail?.[0]?.msg || 'Failed to delete environment';
      setError(errorMessage);
    }
  };

  const handleCleanup = async (id: string, name: string) => {
    if (!window.confirm(`Are you sure you want to clear all data in the "${name}" environment? This will delete all documents, concepts, and relationships but keep the environment itself.`)) {
      return;
    }

    try {
      setLoading(true);
      await api.delete(`/api/v1/admin/cleanup-environment/${id}`);
      setError('');
      // Show success message
      alert(`Environment "${name}" has been cleaned successfully.`);
    } catch (err: any) {
      console.error('Cleanup environment error:', err.response?.data);
      const errorMessage = typeof err.response?.data?.detail === 'string' 
        ? err.response.data.detail 
        : err.response?.data?.detail?.[0]?.msg || 'Failed to cleanup environment';
      setError(errorMessage);
    } finally {
      setLoading(false);
    }
  };

  const openEditDialog = (env: Environment) => {
    setEditingEnvironment(env);
    setFormData({
      name: env.name,
      description: env.description || '',
      // Core settings
      system_prompt: env.settings.system_prompt || '',
      temperature: env.settings.temperature || 0.7,
      adherence_level: env.settings.adherence_level || 0.7,
      inference_allowed: env.settings.inference_allowed !== undefined ? env.settings.inference_allowed : true,
      search_depth: env.settings.search_depth || 2,
      chunk_limit: env.settings.chunk_limit || 10,
      relevance_threshold: env.settings.relevance_threshold || 0.7,
      custom_instructions: env.settings.custom_instructions || '',
      // Personality settings
      tone: env.settings.personality?.tone || 'professional',
      formality: env.settings.personality?.formality || 0.7,
      verbosity: env.settings.personality?.verbosity || 0.5,
      use_examples: env.settings.personality?.use_examples !== undefined ? env.settings.personality.use_examples : true,
      use_analogies: env.settings.personality?.use_analogies || false,
      // Response constraints
      citation_required: env.settings.response_constraints?.citation_required !== undefined ? env.settings.response_constraints.citation_required : true,
      confidence_threshold: env.settings.response_constraints?.confidence_threshold || 0.7,
      acknowledge_uncertainty: env.settings.response_constraints?.acknowledge_uncertainty !== undefined ? env.settings.response_constraints.acknowledge_uncertainty : true,
      avoid_speculation: env.settings.response_constraints?.avoid_speculation || false,
    });
    setCreateDialogOpen(true);
  };

  const resetForm = () => {
    setFormData({
      name: '',
      description: '',
      system_prompt: '',
      temperature: 0.7,
      adherence_level: 0.7,
      inference_allowed: true,
      search_depth: 2,
      chunk_limit: 10,
      relevance_threshold: 0.7,
      custom_instructions: '',
      // Personality
      tone: 'professional',
      formality: 0.7,
      verbosity: 0.5,
      use_examples: true,
      use_analogies: false,
      // Response constraints
      citation_required: true,
      confidence_threshold: 0.7,
      acknowledge_uncertainty: true,
      avoid_speculation: false,
    });
    setError('');
  };

  const handleDialogClose = () => {
    setCreateDialogOpen(false);
    setEditingEnvironment(null);
    resetForm();
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" mt={4}>
        <CircularProgress />
      </Box>
    );
  }

  return (
    <div>
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
        <Typography variant="h4">Environments</Typography>
        <Box display="flex" gap={2}>
          <Tooltip title="Use wizard to create environment">
            <Button
              variant="contained"
              startIcon={<AutoAwesomeIcon />}
              onClick={() => setWizardOpen(true)}
              color="primary"
            >
              Create with Wizard
            </Button>
          </Tooltip>
          <Tooltip title="Create environment manually">
            <Button
              variant="outlined"
              startIcon={<AddIcon />}
              onClick={() => setCreateDialogOpen(true)}
            >
              Manual Create
            </Button>
          </Tooltip>
        </Box>
      </Box>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError('')}>
          {error}
        </Alert>
      )}

      {environments.length === 0 ? (
        <Paper sx={{ p: 3 }}>
          <Typography color="textSecondary">
            No environments created yet. Click "Create Environment" to get started.
          </Typography>
        </Paper>
      ) : (
        <Grid container spacing={3}>
          {environments.map((env) => (
            <Grid item xs={12} md={6} lg={4} key={env.id}>
              <Card>
                <CardContent>
                  <Typography variant="h6" gutterBottom>
                    {env.name}
                  </Typography>
                  <Typography variant="body2" color="textSecondary" paragraph>
                    {env.description || 'No description'}
                  </Typography>
                  
                  {env.settings.system_prompt && (
                    <Box sx={{ mb: 2 }}>
                      <Typography variant="caption" color="text.secondary" display="block" gutterBottom>
                        System Prompt:
                      </Typography>
                      <Paper variant="outlined" sx={{ p: 1, bgcolor: 'grey.50', maxHeight: 100, overflow: 'auto' }}>
                        <Typography variant="caption" sx={{ whiteSpace: 'pre-wrap', fontFamily: 'monospace', fontSize: '0.75rem' }}>
                          {env.settings.system_prompt}
                        </Typography>
                      </Paper>
                    </Box>
                  )}
                  
                  <Box mt={2}>
                    {env.settings.personality && (
                      <>
                        <Chip
                          label={`Tone: ${env.settings.personality.tone}`}
                          size="small"
                          sx={{ mr: 1, mb: 1 }}
                        />
                        <Chip
                          label={`Formality: ${Math.round((env.settings.personality.formality || 0.5) * 100)}%`}
                          size="small"
                          sx={{ mr: 1, mb: 1 }}
                        />
                        <Chip
                          label={`Verbosity: ${Math.round((env.settings.personality.verbosity || 0.5) * 100)}%`}
                          size="small"
                          sx={{ mb: 1 }}
                        />
                      </>
                    )}
                  </Box>
                  
                  <Typography variant="caption" display="block" mt={2}>
                    Created: {new Date(env.created_at).toLocaleDateString()}
                  </Typography>
                </CardContent>
                <CardActions>
                  <IconButton
                    size="small"
                    onClick={() => openEditDialog(env)}
                    title="Edit"
                  >
                    <EditIcon />
                  </IconButton>
                  <IconButton
                    size="small"
                    onClick={() => handleCleanup(env.id, env.name)}
                    title="Clear all data in this environment"
                    color="warning"
                  >
                    <CleanupIcon />
                  </IconButton>
                  <IconButton
                    size="small"
                    onClick={() => handleDelete(env.id)}
                    title="Delete"
                    color="error"
                  >
                    <DeleteIcon />
                  </IconButton>
                </CardActions>
              </Card>
            </Grid>
          ))}
        </Grid>
      )}

      {/* Create/Edit Dialog */}
      <Dialog
        open={createDialogOpen}
        onClose={handleDialogClose}
        maxWidth="sm"
        fullWidth
      >
        <DialogTitle>
          {editingEnvironment ? 'Edit Environment' : 'Create New Environment'}
        </DialogTitle>
        <DialogContent>
          <TextField
            autoFocus
            margin="dense"
            label="Name"
            fullWidth
            variant="outlined"
            value={formData.name}
            onChange={(e) => setFormData({ ...formData, name: e.target.value })}
            sx={{ mb: 2 }}
          />
          
          <TextField
            margin="dense"
            label="Description (optional)"
            fullWidth
            variant="outlined"
            multiline
            rows={2}
            value={formData.description}
            onChange={(e) => setFormData({ ...formData, description: e.target.value })}
            sx={{ mb: 2 }}
          />
          
          <TextField
            margin="dense"
            label="System Prompt"
            fullWidth
            variant="outlined"
            multiline
            rows={6}
            value={formData.system_prompt}
            onChange={(e) => setFormData({ ...formData, system_prompt: e.target.value })}
            sx={{ mb: 2 }}
            helperText="Define the behavior and personality of the AI assistant for this environment"
          />

          {/* Core Settings */}
          <Typography variant="subtitle2" sx={{ mt: 2, mb: 1 }}>
            Core Settings
          </Typography>
          
          <Box sx={{ mb: 2 }}>
            <Typography gutterBottom>Temperature: {formData.temperature.toFixed(1)}</Typography>
            <Slider
              value={formData.temperature}
              onChange={(_, value) => setFormData({ ...formData, temperature: value as number })}
              min={0}
              max={2}
              step={0.1}
              marks={[
                { value: 0, label: 'Factual' },
                { value: 1, label: 'Balanced' },
                { value: 2, label: 'Creative' },
              ]}
              valueLabelDisplay="auto"
            />
          </Box>
          
          <Box sx={{ mb: 2 }}>
            <Typography gutterBottom>Adherence Level: {Math.round(formData.adherence_level * 100)}%</Typography>
            <Slider
              value={formData.adherence_level}
              onChange={(_, value) => setFormData({ ...formData, adherence_level: value as number })}
              min={0}
              max={1}
              step={0.1}
              marks={[
                { value: 0, label: 'Loose' },
                { value: 0.5, label: 'Balanced' },
                { value: 1, label: 'Strict' },
              ]}
              valueLabelDisplay="auto"
              valueLabelFormat={(value) => `${Math.round(value * 100)}%`}
            />
          </Box>
          
          <FormControlLabel
            control={
              <Switch
                checked={formData.inference_allowed}
                onChange={(e) => setFormData({ ...formData, inference_allowed: e.target.checked })}
              />
            }
            label="Allow Inference"
            sx={{ mb: 1 }}
          />
          
          <TextField
            margin="dense"
            label="Custom Instructions"
            fullWidth
            variant="outlined"
            multiline
            rows={2}
            value={formData.custom_instructions}
            onChange={(e) => setFormData({ ...formData, custom_instructions: e.target.value })}
            sx={{ mb: 2 }}
            helperText="Additional instructions for the AI"
          />

          {/* Personality Settings */}
          <Typography variant="subtitle2" sx={{ mt: 2, mb: 1 }}>
            Personality Settings
          </Typography>

          <FormControl fullWidth sx={{ mb: 2 }}>
            <InputLabel>Tone</InputLabel>
            <Select
              value={formData.tone}
              label="Tone"
              onChange={(e) => setFormData({ ...formData, tone: e.target.value })}
            >
              <MenuItem value="professional">Professional</MenuItem>
              <MenuItem value="friendly">Friendly</MenuItem>
              <MenuItem value="academic">Academic</MenuItem>
              <MenuItem value="creative">Creative</MenuItem>
              <MenuItem value="technical">Technical</MenuItem>
            </Select>
          </FormControl>
          
          <Box sx={{ mb: 2 }}>
            <Typography gutterBottom>Formality: {Math.round(formData.formality * 100)}%</Typography>
            <Slider
              value={formData.formality}
              onChange={(_, value) => setFormData({ ...formData, formality: value as number })}
              min={0}
              max={1}
              step={0.1}
              valueLabelDisplay="auto"
              valueLabelFormat={(value) => `${Math.round(value * 100)}%`}
            />
          </Box>
          
          <Box sx={{ mb: 2 }}>
            <Typography gutterBottom>Verbosity: {Math.round(formData.verbosity * 100)}%</Typography>
            <Slider
              value={formData.verbosity}
              onChange={(_, value) => setFormData({ ...formData, verbosity: value as number })}
              min={0}
              max={1}
              step={0.1}
              valueLabelDisplay="auto"
              valueLabelFormat={(value) => `${Math.round(value * 100)}%`}
            />
          </Box>
          
          <FormControlLabel
            control={
              <Switch
                checked={formData.use_examples}
                onChange={(e) => setFormData({ ...formData, use_examples: e.target.checked })}
              />
            }
            label="Use Examples"
            sx={{ mb: 1 }}
          />
          
          <FormControlLabel
            control={
              <Switch
                checked={formData.use_analogies}
                onChange={(e) => setFormData({ ...formData, use_analogies: e.target.checked })}
              />
            }
            label="Use Analogies"
            sx={{ mb: 2 }}
          />

          {/* Response Constraints */}
          <Typography variant="subtitle2" sx={{ mt: 2, mb: 1 }}>
            Response Constraints
          </Typography>
          
          <FormControlLabel
            control={
              <Switch
                checked={formData.citation_required}
                onChange={(e) => setFormData({ ...formData, citation_required: e.target.checked })}
              />
            }
            label="Require Citations"
            sx={{ mb: 1 }}
          />
          
          <FormControlLabel
            control={
              <Switch
                checked={formData.acknowledge_uncertainty}
                onChange={(e) => setFormData({ ...formData, acknowledge_uncertainty: e.target.checked })}
              />
            }
            label="Acknowledge Uncertainty"
            sx={{ mb: 1 }}
          />
          
          <FormControlLabel
            control={
              <Switch
                checked={formData.avoid_speculation}
                onChange={(e) => setFormData({ ...formData, avoid_speculation: e.target.checked })}
              />
            }
            label="Avoid Speculation"
            sx={{ mb: 1 }}
          />

          {/* Learning Settings */}
          <Typography variant="subtitle2" sx={{ mt: 2, mb: 1 }}>
            Learning Settings
          </Typography>
          
          <FormControlLabel
            control={
              <Switch
                checked={formData.learn_from_conversations}
                onChange={(e) => setFormData({ ...formData, learn_from_conversations: e.target.checked })}
              />
            }
            label="Learn from Conversations"
            sx={{ mb: 2 }}
          />
          <FormHelperText sx={{ mt: -2, mb: 2 }}>
            Extract concepts from conversations and add them to the knowledge graph
          </FormHelperText>

          {/* Search Settings */}
          <Typography variant="subtitle2" sx={{ mt: 2, mb: 1 }}>
            Search Settings
          </Typography>
          
          <TextField
            margin="dense"
            label="Search Depth"
            type="number"
            fullWidth
            variant="outlined"
            value={formData.search_depth}
            onChange={(e) => setFormData({ ...formData, search_depth: parseInt(e.target.value) || 2 })}
            sx={{ mb: 2 }}
            InputProps={{ inputProps: { min: 1, max: 5 } }}
          />
          
          <TextField
            margin="dense"
            label="Chunk Limit"
            type="number"
            fullWidth
            variant="outlined"
            value={formData.chunk_limit}
            onChange={(e) => setFormData({ ...formData, chunk_limit: parseInt(e.target.value) || 10 })}
            sx={{ mb: 2 }}
            InputProps={{ inputProps: { min: 1, max: 50 } }}
          />
          
          <Box sx={{ mb: 2 }}>
            <Typography gutterBottom>Relevance Threshold: {Math.round(formData.relevance_threshold * 100)}%</Typography>
            <Slider
              value={formData.relevance_threshold}
              onChange={(_, value) => setFormData({ ...formData, relevance_threshold: value as number })}
              min={0}
              max={1}
              step={0.1}
              valueLabelDisplay="auto"
              valueLabelFormat={(value) => `${Math.round(value * 100)}%`}
            />
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={handleDialogClose}>Cancel</Button>
          <Button
            onClick={editingEnvironment ? handleUpdate : handleCreate}
            variant="contained"
            disabled={!formData.name.trim()}
          >
            {editingEnvironment ? 'Update' : 'Create'}
          </Button>
        </DialogActions>
      </Dialog>
      
      {/* Environment Wizard */}
      <EnvironmentWizard
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
        onSuccess={(environment) => {
          setWizardOpen(false);
          fetchEnvironments(); // Refresh the list
          setError('');
        }}
      />
    </div>
  );
};

export default Environments;